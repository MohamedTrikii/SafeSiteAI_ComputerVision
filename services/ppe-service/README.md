# ppe-service

Main module · port **8002** · owner: Mohamed Triki (issues P5, P6)

> Status: **stub**. Returns valid dummy JSON matching `shared/schemas.py`. No ML yet.

## Goal

Detect PPE / No-PPE (helmet, vest) and decide for each person: `compliant`, `non_compliant` or `to_verify`.

## Routes

| Method | Route | Input | Output |
|---|---|---|---|
| `GET` | `/health` | | `HealthResponse` |
| `POST` | `/v1/ppe/detect` | `image`, `persons` (JSON array of Person), `image_id` (opt.) | `PPEDetectResponse` |

Contracts and examples: [docs/api-contracts.md](../../docs/api-contracts.md). Swagger: http://localhost:8002/docs

## Run alone

```bash
pip install -r services/ppe-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/ppe-service --port 8002 --reload
```

## TODO

- [ ] Load Faster R-CNN weights from `/app/weights` (mounted, git-ignored)
- [ ] Association rule PPE box -> person box (head region / IoA)
- [ ] Status thresholds; `to_verify` when nothing conclusive
- [ ] pytest for the association rule (P6)
