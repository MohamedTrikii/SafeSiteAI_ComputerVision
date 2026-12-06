# vehicle-service

Main module · port **8003** · owner: Ibrahim Ben Abdallah (epic E1)

> Status: **stub**. Returns valid dummy JSON matching `shared/schemas.py`. No ML yet.

## Goal

Detect vehicles / machinery (forklifts, excavators, trucks) and compute person-vehicle proximity (`safe` / `warning` / `danger`).

## Routes

| Method | Route | Input | Output |
|---|---|---|---|
| `GET` | `/health` | | `HealthResponse` |
| `POST` | `/v1/vehicles/detect` | `image`, `persons`, `image_id` (opt.) | `VehicleDetectResponse` |

Contracts and examples: [docs/api-contracts.md](../../docs/api-contracts.md). Swagger: http://localhost:8003/docs

## Run alone

```bash
pip install -r services/vehicle-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/vehicle-service --port 8003 --reload
```

## TODO

- [ ] Train detector on Roboflow forklift / machinery datasets with a commercial-friendly license (no AGPL model)
- [ ] Pixel-to-meter calibration (`PIXELS_PER_METER`, homography later)
- [ ] Distance thresholds from env vars
