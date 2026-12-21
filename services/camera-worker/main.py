"""camera-worker: analyses every registered camera continuously, console open or not (#25).

Reads the cameras from alert-service, analyses the newest frame of each one with the orchestrator at the camera's
interval, and posts the result to alert-service. HTTP only for Docker and the console: ``GET /health`` and
``GET /v1/status`` (one entry per running camera loop),
``GET /v1/cameras/{id}/frame.jpg`` (newest analysed frame, for the zone editor).

Environment          Default                        Meaning
-------------------  -----------------------------  ------------------------------------------------------------
ORCHESTRATOR_URL     http://localhost:8000          analysis
ALERT_SERVICE_URL    http://localhost:8007          cameras (internal route) and observations
WORKER_TOKEN         (required)                     shared secret with alert-service (X-Worker-Token)
SYNC_S               10                             how often the camera list is re-read
OFFLINE_AFTER_S      15                             no new frame for this long: the camera is reported offline
RECONNECT_S          5                              wait before reopening a stream that cannot be opened
HTTP_TIMEOUT_S       60                             analysis timeout (CPU inference takes a few seconds)
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response

from shared.schemas import HealthResponse
from worker import CameraLoop, Clients, Supervisor

SERVICE_NAME = "camera-worker"
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(SERVICE_NAME)


def env_float(name: str, default: float) -> float:
    v = os.getenv(name, "").strip()
    return float(v) if v else default


def supervisor_from_env() -> Supervisor:
    token = os.getenv("WORKER_TOKEN", "").strip()
    if not token:
        raise RuntimeError("WORKER_TOKEN is not set: give camera-worker and alert-service the same secret")
    clients = Clients(os.getenv("ORCHESTRATOR_URL", "http://localhost:8000"),
                      os.getenv("ALERT_SERVICE_URL", "http://localhost:8007"), token,
                      timeout_s=env_float("HTTP_TIMEOUT_S", 60))
    offline, reconnect = env_float("OFFLINE_AFTER_S", 15), env_float("RECONNECT_S", 5)
    return Supervisor(clients, sync_s=env_float("SYNC_S", 10),
                      loop_factory=lambda cam: CameraLoop(cam, clients, offline_after_s=offline, reconnect_s=reconnect))


def create_app(supervisor: Supervisor | None = None) -> FastAPI:
    sup = supervisor or supervisor_from_env()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        sup.start()
        log.info("started: camera list every %g s", sup.sync_s)
        yield
        sup.stop()

    app = FastAPI(title="SafeSiteAI camera-worker", version="0.4.0", lifespan=lifespan)

    @app.get("/health", response_model=HealthResponse)
    def health():
        return HealthResponse(service=SERVICE_NAME)

    @app.get("/v1/status")
    def status():
        return sup.status()

    @app.get("/v1/cameras/{camera_id}/frame.jpg")
    def latest_frame(camera_id: str):
        """Newest analysed frame of a camera: background of the console's zone editor (no stream URL needed)."""
        loop = sup.loops.get(camera_id)
        if loop is None or loop.last_jpeg is None:
            raise HTTPException(404, f"no frame yet for camera {camera_id}")
        return Response(loop.last_jpeg, media_type="image/jpeg")

    return app


app = create_app() if os.getenv("CAMERA_WORKER_NO_APP") != "1" else None
