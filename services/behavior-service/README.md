# behavior-service

Innovation task · port **8005** · owner: unassigned (innovation I2)

> Status: **stub**. Returns valid dummy JSON matching `shared/schemas.py`. No ML yet.

## Goal

Detect phone use and smoking (phone, cigarette) and attach each detection to a person.

## Routes

| Method | Route | Input | Output |
|---|---|---|---|
| `GET` | `/health` | | `HealthResponse` |
| `POST` | `/v1/behaviors/detect` | `image`, `persons`, `image_id` (opt.) | `BehaviorDetectResponse` |

Contracts and examples: [docs/api-contracts.md](../../docs/api-contracts.md). Swagger: http://localhost:8005/docs

## Run alone

```bash
pip install -r services/behavior-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/behavior-service --port 8005 --reload
```

## TODO

- [ ] Data: Open Images `Mobile phone` + a commercial-friendly cigarette dataset (see docs/datasets.md)
- [ ] Kaggle notebook `kaggle/behavior/`
- [ ] Association detection -> person (box containment)
