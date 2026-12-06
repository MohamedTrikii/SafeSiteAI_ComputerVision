# fire-service

Innovation task · port **8006** · owner: unassigned (innovation I1)

> Status: **stub**. Returns valid dummy JSON matching `shared/schemas.py`. No ML yet.

## Goal

Detect fire and smoke; `danger` for fire, `warning` for smoke only.

## Routes

| Method | Route | Input | Output |
|---|---|---|---|
| `GET` | `/health` | | `HealthResponse` |
| `POST` | `/v1/fire/detect` | `image`, `image_id` (opt.) | `FireDetectResponse` |

Contracts and examples: [docs/api-contracts.md](../../docs/api-contracts.md). Swagger: http://localhost:8006/docs

## Run alone

```bash
pip install -r services/fire-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/fire-service --port 8006 --reload
```

## TODO

- [ ] Train on D-Fire (CC0, without its `PublicDataset` images) in `kaggle/fire/`
- [ ] Temporal smoothing for video to reduce false alarms
