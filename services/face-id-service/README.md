# face-id-service

Innovation task · port **8004** · owner: unassigned (innovation I3)

> Status: **stub**. Returns valid dummy JSON matching `shared/schemas.py`. No ML yet.

## Goal

Recognise enrolled workers from several views. Face embeddings from a model whose weights allow commercial use (VGGFace2-trained FaceNet weights do not), head pose yaw/pitch/roll to pick the closest enrolled view, cosine similarity, threshold calibrated on FAR/FRR.

## Routes

| Method | Route | Input | Output |
|---|---|---|---|
| `GET` | `/health` | | `HealthResponse` |
| `POST` | `/v1/faces/identify` | `image`, `persons`, `image_id` (opt.) | `FaceIdResponse` |

Contracts and examples: [docs/api-contracts.md](../../docs/api-contracts.md). Swagger: http://localhost:8004/docs

## Run alone

```bash
pip install -r services/face-id-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/face-id-service --port 8004 --reload
```

## TODO

- [ ] Enrollment script: 4 views per person (front, left, right, up), **with written consent**
- [ ] Gallery of embeddings in `gallery/` (git-ignored, mounted read-only)
- [ ] Head pose estimation and view selection
- [ ] Threshold calibration: FAR/FRR curve, pick the EER or a target FAR
- [ ] Never store raw face photos in the repo
