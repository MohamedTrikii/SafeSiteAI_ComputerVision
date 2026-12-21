"""Frame sources for the video and live modes (OpenCV).

Frames are never resized: zone polygons are in the camera's pixels.
"""

import threading
import time
from collections.abc import Iterator

import cv2
from PIL import Image


def to_pil(frame_bgr) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))


def parse_source(text: str) -> int | str:
    """'0' -> webcam index 0; anything else (rtsp://, http://, file path) is passed to OpenCV as is."""
    text = text.strip()
    return int(text) if text.isdigit() else text


class VideoFile:
    """Reads a video file and yields one frame every `every_s` seconds of video time."""

    def __init__(self, path: str, every_s: float) -> None:
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise ValueError(f"Cannot open the video {path}")
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 25.0
        self.n_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        self.step = max(1, round(self.fps * every_s))

    @property
    def duration_s(self) -> float:
        return self.n_frames / self.fps if self.n_frames else 0.0

    @property
    def n_samples(self) -> int:
        return -(-self.n_frames // self.step) if self.n_frames else 0

    def frames(self) -> Iterator[tuple[float, Image.Image]]:
        """(time in the video in seconds, frame)."""
        idx = 0
        try:
            while True:
                if idx % self.step == 0:
                    ok, frame = self.cap.read()
                    if not ok:
                        return
                    yield idx / self.fps, to_pil(frame)
                elif not self.cap.grab():  # skip without decoding to RGB
                    return
                idx += 1
        finally:
            self.cap.release()


class LiveSource:
    """Live camera (RTSP / HTTP stream or webcam index).

    A background thread reads the stream continuously and keeps only the newest frame, so the analysis always gets
    the current image instead of a frame that waited in the camera buffer while the previous one was analysed.
    """

    def __init__(self, source: int | str, reconnect_s: float = 2.0) -> None:
        self.source = source
        self.reconnect_s = reconnect_s
        self._frame = None
        self._frame_time = 0.0
        self._error: str | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._cap = self._open()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _open(self) -> cv2.VideoCapture:
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            raise ValueError(f"Cannot open the camera {self.source!r}")
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _run(self) -> None:
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if ok:
                with self._lock:
                    self._frame, self._frame_time, self._error = frame, time.time(), None
                continue
            # Stream cut (network, camera reboot) or end of a file: reopen after a pause.
            with self._lock:
                self._error = f"camera {self.source!r} not sending frames, reconnecting..."
            self._cap.release()
            if self._stop.wait(self.reconnect_s):
                break
            try:
                self._cap = self._open()
            except ValueError:
                continue
        self._cap.release()

    def latest(self, newer_than: float = 0.0) -> tuple[float, Image.Image] | None:
        """Newest frame captured after `newer_than` (epoch seconds), or None."""
        with self._lock:
            if self._frame is None or self._frame_time <= newer_than:
                return None
            return self._frame_time, to_pil(self._frame)

    @property
    def error(self) -> str | None:
        with self._lock:
            return self._error

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
