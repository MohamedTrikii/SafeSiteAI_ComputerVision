# person-service

Main module · port **8001** · owner: Skandar Souissi (epic E2)

> Status: **stub**. Returns valid dummy JSON matching `shared/schemas.py`. No ML yet.

## Goal

Detect every person in the image (and track them across frames for video). Persons are the anchor for PPE, proximity, zones, behaviours and face ID.

## Routes

| Method | Route | Input | Output |
|---|---|---|---|
| `GET` | `/health` | | `HealthResponse` |
| `POST` | `/v1/persons/detect` | `image` (file), `image_id` (opt.) | `PersonDetectResponse` |

Contracts and examples: [docs/api-contracts.md](../../docs/api-contracts.md). Swagger: http://localhost:8001/docs

## Run alone

```bash
pip install -r services/person-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/person-service --port 8001 --reload
```

## TODO

- [ ] Pretrained COCO detector baseline (class person), score threshold
- [ ] Fine-tune on Open Images `Person` + site images (Kaggle notebook `kaggle/person/`)
- [ ] Tracking (`track_id`) for video streams
- [ ] Evaluation: mAP@50, recall on small/far persons
