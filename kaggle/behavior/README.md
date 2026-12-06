# Kaggle: behavior

Owner: unassigned (innovation I2). Weights go to `services/behavior-service/weights/` (git-ignored).

## Data

Open Images V7 `Mobile phone` (CC BY) + a Roboflow cigarette dataset with a CC BY 4.0, MIT or CC0 license. Details and links: [docs/datasets.md](../../docs/datasets.md).
Prepare the data once and publish it as a **private Kaggle Dataset** `safesiteai-behavior-data` shared with the team,
then add `"<owner>/safesiteai-behavior-data"` to `dataset_sources` in `kernel-metadata.json`.

## Run

1. Kaggle API token in `~/.kaggle/kaggle.json` (never committed). See the root README.
2. Replace `<kaggle-username>` in `kernel-metadata.json`.
3. API keys (e.g. `ROBOFLOW_API_KEY`) go in **Kaggle Secrets** and are attached to the notebook, never in code.
4. Push and run on GPU (`enable_gpu: true`):
   ```bash
   kaggle kernels push -p kaggle/behavior
   kaggle kernels status <kaggle-username>/safesiteai-behavior-training
   kaggle kernels output <kaggle-username>/safesiteai-behavior-training -p services/behavior-service/weights
   ```

## TODO

- [ ] Data preparation notebook + private Kaggle Dataset `safesiteai-behavior-data`
- [ ] Training notebook
- [ ] Evaluation (mAP@50, mAP@50:95, per-class precision / recall) saved to `metrics.json`
