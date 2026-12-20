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
   * boxes under their class threshold are ignored (default: the checkpoint's `score_threshold`, chosen on val for
     No-PPE recall ≥ 0.90: **0.40** for model v2, 0.30 for v1; or `score_thresholds`, one per class, when the
     checkpoint has them);
   * each box goes to the person box that covers the largest share of it (IoA ≥ 0.5); ties go to the person that
     contains the box centre, then to the smaller person box (the closer person); boxes outside every person are
     dropped and logged;
   * status, **model v2** (4 classes: helmet, vest, no_helmet, no_vest): a missing required item
     (`PPE_REQUIRED`, default helmet and vest) → `non_compliant`; every required item seen worn → `compliant`;
     otherwise, e.g. a helmet but no visible vest → `to_verify`;
   * status, **model v1** (2 classes, cannot tell a helmet from a vest): any No-PPE → `non_compliant`; else any PPE
     → `compliant`; else `to_verify`;
   * the API labels stay `PPE` / `No-PPE` for both models (contract unchanged).
3. **No person** in the request: the image is only checked, no inference, `ppe` is `[]`.

**Degraded mode**: if the weights file is missing or unreadable, the service still starts, logs
`DEGRADED MODE`, and answers `to_verify` for every person.

## Configuration (environment variables, all optional)

| Variable | Default | Meaning |
|---|---|---|
| `PPE_WEIGHTS` | `weights/ppe_fasterrcnn_best.pth` | checkpoint path |
| `PPE_SCORE_THRESHOLD` | checkpoint `score_threshold` (v2: 0.40) | min score of a PPE box |
| `NO_PPE_SCORE_THRESHOLD` | checkpoint `score_threshold` (v2: 0.40) | min score of a No-PPE box (lower = fewer missed alerts, more false ones) |
| | | setting one of these two replaces the checkpoint's per-class thresholds for that label |
| `PPE_ASSOC_MIN_IOA` | 0.5 | min share of a box inside a person box |
| `PPE_REQUIRED` | `helmet,vest` | items a person must wear; model v2 only (`helmet`, `vest` or `helmet,vest`) |
| `PPE_DEVICE` | `auto` | `auto`, `cpu` or `cuda` |
| `PPE_NUM_THREADS` | torch default | CPU threads |
| `PPE_MIN_SIZE`, `PPE_MAX_SIZE` | checkpoint (v2: 800, 1333) | model resize: lower is faster but misses small heads |
| `LOG_LEVEL` | `INFO` | |

## Weights

```bash
kaggle kernels output mtrikii/safesiteai-ppe4-training -p services/ppe-service/weights
```

This is model v2 (4 classes, the current model, results in [docs/ppe-model.md](../../docs/ppe-model.md#model-v2-results)); model v1 is
the output of `mtrikii/safesiteai-ppe-training`. Only `ppe_fasterrcnn_best.pth` is needed (170 MB). Never commit it (`weights/` is git-ignored and docker-ignored).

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

* **Speed** (model v2, 800 px): about 4.4 s per image on 4 CPU cores (2 to 3 s on a recent laptop), 0.26 s on a T4
  GPU. For live video use a GPU, or `PPE_MIN_SIZE=640` (3.1 s on 4 cores, same recall, a few more false alarms).
* **Model v2: a missing vest is not reliable yet** (`no_vest` recall 0.67, precision 0.43, against 0.94 / 0.79 for
  `no_helmet`): with the default `PPE_REQUIRED=helmet,vest` expect false "no vest" alerts. `PPE_REQUIRED=helmet`
  alerts on helmets only. Cause and fix: [docs/ppe-model.md](../../docs/ppe-model.md#model-v2-results).
* **Model v1: helmet and vest are one class.** `PPE` means "a helmet or a vest", so with v1 the service cannot require
  *both*: a worker with a helmet and no vest is `compliant` unless the model also finds the missing vest. Model v2
  (4 classes, issue P16) fixes this; the service already accepts its checkpoint.
* **Windows CPU**: PyTorch on Windows sometimes crashes (access violation) in the test run; the tests are reliable on
  Linux (Docker, CI).
* A PPE / No-PPE box outside every person box is dropped: the alert depends on person-service finding the person.
