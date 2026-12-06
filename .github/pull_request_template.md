Closes #

## What changed

-

## How it was tested

- [ ] `docker compose up --build`, all `/health` OK
- [ ] `curl -F "image=@..." http://localhost:8000/v1/analyze` returns a valid `AnalyzeResponse`
- [ ] Unit tests: `pytest`
- Other:

## Metrics / screenshots

<!-- Model work: Kaggle notebook version, mAP@50, mAP@50:95, per-class precision / recall, sample images. -->

## Checklist

- [ ] No weights, datasets, images or secrets committed
- [ ] `shared/schemas.py` unchanged, or changed with `docs/api-contracts.md` and approval of all 3 members
