"""camera-worker core: one loop per enabled camera, kept in step with alert-service (#25).

* Supervisor: every ``sync_s`` seconds, reads the cameras from alert-service and starts, restarts (URL or interval
  changed) or stops one CameraLoop per enabled camera. Cameras are added or removed without restarting anything.
* CameraLoop: keeps the stream open (newest frame only, reconnection: ``LiveSource`` of the dashboard), and every
  ``analysis_interval_s`` sends the newest frame to the orchestrator, then the result to alert-service as an
  Observation. A camera that cannot be opened, or sends no new frame for ``offline_after_s``, is reported offline;
  alert-service marks it online again with its next observation.
"""

from __future__ import annotations

import io
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Protocol

import requests
from PIL import Image

from shared.schemas import Camera

log = logging.getLogger("camera-worker")


class Source(Protocol):
    def latest(self, newer_than: float = 0.0) -> tuple[float, Image.Image] | None: ...
    def stop(self) -> None: ...


def open_live(url: str) -> Source:
    """Default source: the dashboard's LiveSource (OpenCV, newest frame, reconnection). Raises ValueError."""
    from stream import LiveSource, parse_source
    return LiveSource(parse_source(url))


class Clients:
    """HTTP calls to the orchestrator and alert-service."""

    def __init__(self, orchestrator_url: str, alert_url: str, token: str, timeout_s: float = 60):
        self.orchestrator_url, self.alert_url = orchestrator_url.rstrip("/"), alert_url.rstrip("/")
        self.headers = {"X-Worker-Token": token}
        self.timeout_s = timeout_s
        self.http = requests.Session()

    def cameras(self) -> list[Camera]:
        r = self.http.get(f"{self.alert_url}/internal/cameras", headers=self.headers, timeout=10)
        r.raise_for_status()
        return [Camera.model_validate(c) for c in r.json()]

    def analyze(self, jpeg: bytes) -> dict:
        r = self.http.post(f"{self.orchestrator_url}/v1/analyze", files={"image": ("frame.jpg", jpeg, "image/jpeg")},
                           timeout=self.timeout_s)
        r.raise_for_status()
        return r.json()

    def observe(self, camera_id: str, at: datetime, analysis: dict, jpeg: bytes) -> list[dict]:
        obs = {"camera_id": camera_id, "captured_at": at.isoformat(), "analysis": analysis}
        r = self.http.post(f"{self.alert_url}/v1/observations", files={"image": ("frame.jpg", jpeg, "image/jpeg")},
                           data={"observation": json.dumps(obs)}, timeout=30)
        r.raise_for_status()
        return r.json()["alerts"]

    def status(self, camera_id: str, status: str) -> None:
        r = self.http.post(f"{self.alert_url}/internal/cameras/{camera_id}/status", json={"status": status},
                           headers=self.headers, timeout=10)
        r.raise_for_status()


def to_jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=90)
    return buf.getvalue()


@dataclass
class LoopState:
    state: str = "starting"             # starting, online, offline
    last_frame_at: float | None = None
    analyses: int = 0
    alerts: int = 0
    errors: int = 0
    last_error: str | None = None
    started_at: float = field(default_factory=time.time)


class CameraLoop:
    def __init__(self, cam: Camera, clients: Clients, open_source: Callable[[str], Source] = open_live,
                 offline_after_s: float = 15.0, reconnect_s: float = 5.0, clock: Callable[[], float] = time.time):
        self.cam, self.clients, self.open_source = cam, clients, open_source
        self.offline_after_s, self.reconnect_s, self.clock = offline_after_s, reconnect_s, clock
        self.source: Source | None = None
        self.last_jpeg: bytes | None = None        # newest analysed frame, for the console's zone editor
        self.st = LoopState(started_at=clock())
        self._last_t = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # one iteration: returns the seconds to wait before the next one
    def step(self) -> float:
        if self.source is None:
            try:
                self.source = self.open_source(self.cam.url)
            except Exception as e:              # camera unreachable: report, retry later
                self._offline(f"cannot open the stream: {e}")
                return self.reconnect_s
        got = self.source.latest(newer_than=self._last_t)
        if got is None:
            since = self.st.last_frame_at or self.st.started_at
            if self.clock() - since >= self.offline_after_s:
                self._offline(f"no new frame for {self.offline_after_s:g} s")
            return min(self.cam.analysis_interval_s, 1.0)
        t, img = got
        self._last_t, self.st.last_frame_at = t, t
        self.st.state = "online"
        begin = self.clock()
        try:
            jpeg = to_jpeg(img)
            self.last_jpeg = jpeg
            analysis = self.clients.analyze(jpeg)
            alerts = self.clients.observe(self.cam.id, datetime.fromtimestamp(t, timezone.utc), analysis, jpeg)
            self.st.analyses += 1
            self.st.alerts += len(alerts)
            self.st.last_error = None
        except requests.RequestException as e:  # orchestrator or alert-service down: keep going
            self.st.errors += 1
            self.st.last_error = f"{type(e).__name__}: {e}"
            log.warning("camera %s: %s", self.cam.id, self.st.last_error)
        return max(0.0, self.cam.analysis_interval_s - (self.clock() - begin))

    def _offline(self, why: str) -> None:
        self.st.last_error = why
        if self.st.state == "offline":
            return
        self.st.state = "offline"
        log.warning("camera %s offline: %s", self.cam.id, why)
        try:
            self.clients.status(self.cam.id, "offline")
        except requests.RequestException as e:
            log.warning("camera %s: cannot report offline: %s", self.cam.id, e)

    # thread
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name=f"cam-{self.cam.id}", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                wait = self.step()
            except Exception:                   # never let one camera kill its thread
                log.exception("camera %s: unexpected error", self.cam.id)
                wait = self.reconnect_s
            self._stop.wait(wait)

    def stop(self) -> None:
        self._stop.set()
        if self.source is not None:
            self.source.stop()
        if self._thread is not None:
            self._thread.join(timeout=10)


class Supervisor:
    def __init__(self, clients: Clients, sync_s: float = 10.0, loop_factory: Callable[[Camera], CameraLoop] | None = None):
        self.clients, self.sync_s = clients, sync_s
        self.loop_factory = loop_factory or (lambda cam: CameraLoop(cam, clients))
        self.loops: dict[str, CameraLoop] = {}
        self.last_sync_error: str | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def sync(self) -> None:
        try:
            cams = {c.id: c for c in self.clients.cameras() if c.enabled}
            self.last_sync_error = None
        except requests.RequestException as e:   # alert-service down: keep the running loops
            self.last_sync_error = f"{type(e).__name__}: {e}"
            log.warning("cannot read the cameras: %s", self.last_sync_error)
            return
        for cid, loop in list(self.loops.items()):
            cam = cams.get(cid)
            if cam is None or (cam.url, cam.analysis_interval_s) != (loop.cam.url, loop.cam.analysis_interval_s):
                loop.stop()
                del self.loops[cid]
                log.info("camera %s stopped%s", cid, "" if cam is None else " (settings changed)")
        for cid, cam in cams.items():
            if cid not in self.loops:
                self.loops[cid] = self.loop_factory(cam)
                self.loops[cid].start()
                log.info("camera %s started: %s, every %g s", cid, cam.name, cam.analysis_interval_s)

    def status(self) -> dict:
        return {"cameras": {cid: {"name": l.cam.name, **l.st.__dict__} for cid, l in self.loops.items()},
                "last_sync_error": self.last_sync_error}

    def start(self) -> None:
        def run():
            while not self._stop.is_set():
                self.sync()
                self._stop.wait(self.sync_s)
        self._thread = threading.Thread(target=run, name="supervisor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
        for loop in self.loops.values():
            loop.stop()
        self.loops.clear()
