# camera-worker (HSE console, #25)

Analyses every registered camera continuously, **console open or not**: CRISP-DM phase 6, deployment
([report, section 2.11](../../docs/report/02-ppe-module.md)).

```
alert-service (cameras) ──> camera-worker ──frame──> orchestrator ──analysis──> camera-worker ──Observation──> alert-service
```

* **One loop per enabled camera** ([`worker.py`](worker.py)). The stream reader is the dashboard's `LiveSource`
  ([`dashboard/stream.py`](../../dashboard/stream.py)): it keeps only the newest frame and reconnects on its own.
* **Interval per camera**: `analysis_interval_s` of the camera (default 3 s); the analysis time is deducted.
* **Status**: a camera that cannot be opened, or sends no new frame for `OFFLINE_AFTER_S`, is reported `offline` to
  alert-service; its next observation sets it `online` again, with `last_frame_at`.
* **No restart**: every `SYNC_S` the camera list is re-read; added, removed, disabled or edited cameras (URL,
  interval) start, stop or restart their loop. If alert-service is down, running loops go on.
* A failing orchestrator or alert-service is counted (`errors`, `last_error`), never fatal.

The full stream URL (with its password) is read from alert-service's internal route `GET /internal/cameras`, with
the shared secret `WORKER_TOKEN`: the public API always masks it.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `ORCHESTRATOR_URL` | `http://localhost:8000` | analysis |
| `ALERT_SERVICE_URL` | `http://localhost:8007` | cameras and observations |
| `WORKER_TOKEN` | required | same value as alert-service's `WORKER_TOKEN` |
| `SYNC_S` | 10 | camera list refresh |
| `OFFLINE_AFTER_S` | 15 | silence before `offline` |
| `RECONNECT_S` | 5 | retry delay for a stream that cannot be opened |
| `HTTP_TIMEOUT_S` | 60 | analysis timeout (CPU inference: a few seconds) |

`GET /health`, and `GET /v1/status`: per camera `state` (starting / online / offline), `last_frame_at`, `analyses`,
`alerts`, `errors`, `last_error`. Port **8009**.

## Test

```bash
cd services/camera-worker
pip install -r requirements-dev.txt
py -m pytest -q          # fake streams and HTTP clients: no camera, no network
```

Checked end to end on 2026-12-21 with a real alert-service and a video file as the camera (orchestrator simulated):
one alert raised after 3 analyses, repeats extending it, evidence served, the loop stopped as soon as the camera was
disabled.
