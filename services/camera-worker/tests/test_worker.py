"""CameraLoop and Supervisor with fake streams and fake HTTP clients: no camera, no network."""

import requests
from fastapi.testclient import TestClient
from PIL import Image

from main import create_app
from shared.schemas import Camera
from worker import CameraLoop, Supervisor


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeSource:
    def __init__(self):
        self.frames = []          # (time, image) pushed by the test
        self.stopped = False

    def latest(self, newer_than=0.0):
        new = [f for f in self.frames if f[0] > newer_than]
        return new[-1] if new else None   # newest frame only

    def stop(self):
        self.stopped = True


class FakeClients:
    def __init__(self, cams=()):
        self.cams = list(cams)
        self.analyzed, self.observed, self.statuses = 0, [], []
        self.fail_analyze = False

    def cameras(self):
        if self.cams is None:
            raise requests.ConnectionError("alert-service down")
        return self.cams

    def analyze(self, jpeg):
        if self.fail_analyze:
            raise requests.ConnectionError("orchestrator down")
        self.analyzed += 1
        return {"image_id": "i", "persons": [], "ppe": [], "vehicles": [], "proximity": [], "zones": [],
                "processing_ms": 1}

    def observe(self, camera_id, at, analysis, jpeg):
        self.observed.append((camera_id, at))
        return [{"id": "al-1"}]

    def status(self, camera_id, status):
        self.statuses.append((camera_id, status))


def cam(cid="cam-1", interval=3.0, url="rtsp://x", enabled=True):
    return Camera(id=cid, name=cid, url=url, site="A", analysis_interval_s=interval, enabled=enabled)


IMG = Image.new("RGB", (64, 48))


def test_analyses_the_newest_frame_once():
    src, clients, clock = FakeSource(), FakeClients(), Clock()
    loop = CameraLoop(cam(), clients, open_source=lambda url: src, clock=clock)
    src.frames = [(1.0, IMG), (2.0, IMG)]
    assert loop.step() == 3.0                       # interval minus the (zero) analysis time
    assert clients.analyzed == 1 and clients.observed[0][1].timestamp() == 2.0   # frame 1 skipped: newest only
    assert loop.st.state == "online" and loop.st.alerts == 1
    loop.step()
    assert clients.analyzed == 1                    # no new frame: nothing sent twice


def test_offline_when_stream_cannot_open_then_retries():
    clients = FakeClients()

    def broken(url):
        raise ValueError("Cannot open the camera")
    loop = CameraLoop(cam(), clients, open_source=broken, reconnect_s=5)
    assert loop.step() == 5 and loop.step() == 5
    assert clients.statuses == [("cam-1", "offline")]   # reported once, not at every retry


def test_offline_after_silence():
    src, clients, clock = FakeSource(), FakeClients(), Clock()
    loop = CameraLoop(cam(), clients, open_source=lambda url: src, offline_after_s=15, clock=clock)
    src.frames = [(clock.t, IMG)]
    loop.step()
    clock.t += 10
    loop.step()
    assert clients.statuses == []
    clock.t += 6
    loop.step()
    assert clients.statuses == [("cam-1", "offline")] and loop.st.state == "offline"
    src.frames.append((clock.t, IMG))
    loop.step()
    assert loop.st.state == "online"                # back: alert-service sets online with the observation


def test_service_down_is_counted_not_fatal():
    src, clients = FakeSource(), FakeClients()
    clients.fail_analyze = True
    loop = CameraLoop(cam(), clients, open_source=lambda url: src)
    src.frames = [(1.0, IMG)]
    loop.step()
    assert loop.st.errors == 1 and "orchestrator down" in loop.st.last_error and clients.observed == []


class NoThreadLoop(CameraLoop):
    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


def test_supervisor_follows_the_camera_list():
    clients = FakeClients([cam("a"), cam("b"), cam("c", enabled=False)])
    sup = Supervisor(clients, loop_factory=lambda c: NoThreadLoop(c, clients, open_source=lambda u: FakeSource()))
    sup.sync()
    assert sorted(sup.loops) == ["a", "b"]          # disabled camera: no loop
    old_a = sup.loops["a"]
    clients.cams = [cam("a", interval=1.0), cam("d")]
    sup.sync()
    assert sorted(sup.loops) == ["a", "d"]          # b removed, d added, without restart
    assert old_a.stopped and sup.loops["a"] is not old_a and sup.loops["a"].cam.analysis_interval_s == 1.0


def test_supervisor_keeps_loops_when_alert_service_is_down():
    clients = FakeClients([cam("a")])
    sup = Supervisor(clients, loop_factory=lambda c: NoThreadLoop(c, clients, open_source=lambda u: FakeSource()))
    sup.sync()
    clients.cams = None
    sup.sync()
    assert list(sup.loops) == ["a"] and "alert-service down" in sup.last_sync_error


def test_http_status():
    clients = FakeClients([cam("a")])
    sup = Supervisor(clients, sync_s=3600,
                     loop_factory=lambda c: NoThreadLoop(c, clients, open_source=lambda u: FakeSource()))
    with TestClient(create_app(sup)) as client:
        assert client.get("/health").json()["service"] == "camera-worker"
        assert client.get("/v1/status").json()["cameras"]["a"]["state"] == "starting"


def test_latest_frame_route():
    clients, src = FakeClients([cam("a")]), FakeSource()
    sup = Supervisor(clients, sync_s=3600, loop_factory=lambda c: NoThreadLoop(c, clients, open_source=lambda u: src))
    with TestClient(create_app(sup)) as client:
        assert client.get("/v1/cameras/a/frame.jpg").status_code == 404     # nothing analysed yet
        src.frames = [(1.0, IMG)]
        sup.loops["a"].step()
        r = client.get("/v1/cameras/a/frame.jpg")
        assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"          # JPEG
