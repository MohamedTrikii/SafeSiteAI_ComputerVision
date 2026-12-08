# ppe-service

Main module · port **8002** · owner: Mohamed Triki (issues P5, P6)

Detects PPE / No-PPE (helmet, vest) and decides for each person: `compliant`, `non_compliant` or `to_verify`.
Model: Faster R-CNN trained on Kaggle, results in [docs/ppe-model.md](../../docs/ppe-model.md).

## Routes

| Method | Route | Input | Output |
|---|---|---|---|
| `GET` | `/health` | | `HealthResponse` |
| `POST` | `/v1/ppe/detect` | `image`, `persons` (JSON array of Person), `image_id` (opt.) | `PPEDetectResponse` |

Contracts and examples: [docs/api-contracts.md](../../docs/api-contracts.md). Swagger: http://localhost:8002/docs

## How it works

1. **Detector** ([`detector.py`](detector.py)): the model runs once on the whole image and returns PPE / No-PPE
   boxes in original image pixels. Loaded once at startup from `weights/ppe_fasterrcnn_best.pth`
   (`/app/weights` in Docker, mounted, git-ignored), with `torch.load(weights_only=True)`.
2. **Association** ([`association.py`](association.py), no torch):
   * boxes under their class threshold are ignored (default: the checkpoint's `score_threshold`, **0.30**, chosen on
     val for No-PPE recall ≥ 0.90);
   * each box goes to the person box that covers the largest share of it (IoA ≥ 0.5); ties go to the person that
     contains the box centre, then to the smaller person box (the closer person); boxes outside every person are
     dropped and logged;
   * status: any No-PPE → `non_compliant`; else any PPE → `compliant`; else `to_verify`.
3. **No person** in the request: the image is only checked, no inference, `ppe` is `[]`.

**Degraded mode**: if the weights file is missing or unreadable, the service still starts, logs
`DEGRADED MODE`, and answers `to_verify` for every person.

## Configuration (environment variables, all optional)

| Variable | Default | Meaning |
|---|---|---|
| `PPE_WEIGHTS` | `weights/ppe_fasterrcnn_best.pth` | checkpoint path |
| `PPE_SCORE_THRESHOLD` | checkpoint `score_threshold` (0.30) | min score of a PPE box |
| `NO_PPE_SCORE_THRESHOLD` | checkpoint `score_threshold` (0.30) | min score of a No-PPE box (lower = fewer missed alerts, more false ones) |
| `PPE_ASSOC_MIN_IOA` | 0.5 | min share of a box inside a person box |
| `PPE_DEVICE` | `auto` | `auto`, `cpu` or `cuda` |
| `PPE_NUM_THREADS` | torch default | CPU threads |
| `PPE_MIN_SIZE`, `PPE_MAX_SIZE` | checkpoint (640, 1024) | model resize: lower is faster but misses small heads |
| `LOG_LEVEL` | `INFO` | |

## Weights

```bash
kaggle kernels output mtrikii/safesiteai-ppe-training -p services/ppe-service/weights
```

Only `ppe_fasterrcnn_best.pth` is needed (170 MB). Never commit it (`weights/` is git-ignored and docker-ignored).

## Run alone

```bash
pip install -r services/ppe-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/ppe-service --port 8002
```

With Docker: `docker compose up --build ppe-service`.

## Tests (P6)

```bash
pip install -r services/ppe-service/requirements-dev.txt
python -m pytest services/ppe-service/tests -q
```

The association tests and the degraded-mode API tests need no weights, no GPU and no model. One extra test
loads the real model when `weights/ppe_fasterrcnn_best.pth` is present (skip it with `PPE_SKIP_MODEL_TESTS=1`).

## Limits

* **Speed**: about 3.4 s per image on 4 CPU cores (7 to 8 s on a laptop), 0.16 s on a T4 GPU. For live video use a
  GPU, or `PPE_MIN_SIZE=480` at the cost of small heads.
* **Helmet and vest are one class.** `PPE` means "a helmet or a vest" and `No-PPE` "a bare head or a missing vest", so
  the service cannot require *both* a helmet and a vest: a worker with a helmet and no vest is `compliant` unless the
  model also finds the missing vest (weak on some sources, see docs/ppe-model.md). Fix: split the classes
  (`helmet`, `vest`, `no_helmet`, `no_vest`) in the next dataset version.
* A PPE / No-PPE box outside every person box is dropped: the alert depends on person-service finding the person.
