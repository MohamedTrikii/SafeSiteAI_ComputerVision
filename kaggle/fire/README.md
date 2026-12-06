# Kaggle: fire

Owner: unassigned (innovation I1). Weights go to `services/fire-service/weights/` (git-ignored).

## Data

D-Fire (CC0, fire + smoke, YOLO format), without its `PublicDataset` images (third-party terms). Details and links: [docs/datasets.md](../../docs/datasets.md).
Prepare the data once and publish it as a **private Kaggle Dataset** `safesiteai-fire-data` shared with the team,
then add `"<owner>/safesiteai-fire-data"` to `dataset_sources` in `kernel-metadata.json`.

## Run

1. Kaggle API token in `~/.kaggle/kaggle.json` (never committed). See the root README.
2. Replace `<kaggle-username>` in `kernel-metadata.json`.
3. API keys (e.g. `ROBOFLOW_API_KEY`) go in **Kaggle Secrets** and are attached to the notebook, never in code.
4. Push and run on GPU (`enable_gpu: true`):
   ```bash
   kaggle kernels push -p kaggle/fire
   kaggle kernels status <kaggle-username>/safesiteai-fire-training
   kaggle kernels output <kaggle-username>/safesiteai-fire-training -p services/fire-service/weights
   ```

## TODO

- [ ] Data preparation notebook + private Kaggle Dataset `safesiteai-fire-data`
- [ ] Training notebook
- [ ] Evaluation (mAP@50, mAP@50:95, per-class precision / recall) saved to `metrics.json`
