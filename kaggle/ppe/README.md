# Kaggle: PPE module

Owner: Mohamed Triki. Two Kaggle notebooks:

| Folder | Notebook | Kernel | Issues |
|---|---|---|---|
| `kaggle/ppe/` | [`prepare_ppe_data.ipynb`](prepare_ppe_data.ipynb) | `mtrikii/safesiteai-ppe-data-prep` (CPU, internet on) | P1, P2 |
| `kaggle/ppe/train/` | [`train_ppe.ipynb`](train/train_ppe.ipynb) | `mtrikii/safesiteai-ppe-v4b-training` (GPU, model v4b); v4: `mtrikii/safesiteai-ppe-v4-training`; v3: `mtrikii/safesiteai-ppe12-training` (+ `-s2`); v2: `mtrikii/safesiteai-ppe4-training` | P3, P4, P16, P17 |

The data notebook merges 4 commercially usable sources. `CLASS_SCHEME` picks the classes:

| Scheme | Classes | Output | Model |
|---|---|---|---|
| `"12class"` (default) | helmet, vest, gloves, goggles, boots, mask, each also `no_*` | `safesiteai-ppe12-data`, read by the training kernel from the prep kernel's output (`kernel_sources`, nothing to publish) | v3; **v4** (cut down to 4 classes and 4 sources by the training notebook) |
| `"4class"` | helmet, vest, no_helmet, no_vest | `safesiteai-ppe4-data` (same way) | v2 (kernel `mtrikii/safesiteai-ppe4-training`, version 2) |
| `"2class"` | PPE, No-PPE | `safesiteai-ppe-data`, published as a private Kaggle Dataset | v1 (kernel `mtrikii/safesiteai-ppe-training`, version 3) |

The images holding helmet or vest boxes keep the same train / val / test split in every scheme (checked image by
image), so v1, v2 and v3 are tested on the same images for helmet and vest. The 12-class scheme adds the images that
only hold the new items, and stores per image the classes its source labels (`annotated_category_ids`): the sources
do not label the same items (Hard Hat Workers: heads only), and the training notebook only learns and evaluates on an
image the classes its source labels (federated loss).

> **Current model: v2** (`safesiteai-ppe4-training` version 2): No-PPE recall **0.883** and precision 0.698 (helmet
> and vest merged, same test images as v1: 0.878 / 0.672) at the threshold 0.40 chosen on val, 259 ms / image on a T4.
> Model v3 (six items) is trained but not deployed; model v4 (v2's classes, v3's method) is the next candidate.
> Details and error analysis: [docs/ppe-model.md](../../docs/ppe-model.md).

All commands run from the **repo root** (`safesiteai/`).

> Shortcut for every step below: `scripts/kaggle.sh` (`push`, `status`, `output`, `publish`), see the
> [team guide](../../docs/guide-equipe.md#6-kaggle-entraînement-gpu).

## 1. One-time setup: Kaggle API token

```bash
pip install kaggle
```

1. kaggle.com: avatar > **Settings** > **API** > **Generate New Token** (or `py -m kaggle auth login`, but that
   session expires after a while).
2. Save the token in `C:\Users\<you>\.kaggle\access_token` (Windows) or `~/.kaggle/access_token` (`chmod 600`).
   Older CLIs use `kaggle.json` (*Create Legacy API Key*) in the same folder.
3. Check: `bash scripts/kaggle.sh whoami`

The token is a password: **never** paste it in a chat or copy it into the repo. Internet in a kernel needs a phone-verified account.

## 2. Raw sources: private Kaggle Datasets

The notebook does not download anything: each source is a private Kaggle Dataset mounted at
`/kaggle/input/<slug>` (listed in `kernel-metadata.json` > `dataset_sources`). This avoids the Kaggle Secret
for the Roboflow key, which fails on some accounts.

| Source (`name`) | Kaggle Dataset | Format | License |
|---|---|---|---|
| Construction Site Safety v30 (`css`) | `mtrikii/safesiteai-ppe-raw` | COCO | CC BY 4.0 |
| Hard Hat Workers v10 (`hhw`) | `mtrikii/safesiteai-hardhat-raw` | COCO | Public Domain |
| Ultralytics Construction-PPE (`ucppe`) | `mtrikii/safesiteai-ultralytics-ppe-raw` | YOLO | CC BY 4.0 |
| PPE-Unified v1.1 (`ppeu`), folder `v1.1/` | `quocdatlam/ppe-unified-v1fix-v11` (public, attached as is) | YOLO | CC BY 4.0 |
| Field reviews (`field`, optional, train only) | `mtrikii/safesiteai-field-reviews` | COCO | own data |

**Field reviews** (P15, #29, CRISP-DM phase 6 back to phases 2-3): alerts judged in the HSE console, exported by
alert-service (`GET /v1/export`, see [services/alert-service/README.md](../../services/alert-service/README.md)).
Confirmed alerts give `no_<item>` boxes, false alarms "PPE worn" give `<item>` boxes (the model's errors). Faces
are pixelated and only the reviewed items are labelled (file name prefix = annotation group). Never committed:

```bash
mkdir -p ../kaggle-data/safesiteai-field-reviews && cd ../kaggle-data/safesiteai-field-reviews
curl -o field.zip "http://<console host>:8007/v1/export" && unzip -o field.zip && rm field.zip
# add dataset-metadata.json (id mtrikii/safesiteai-field-reviews, private), then from the repo:
bash scripts/kaggle.sh publish ../kaggle-data/safesiteai-field-reviews
```

Add `mtrikii/safesiteai-field-reviews` to `dataset_sources` of the prep kernel: all its images go to train, so
val / test stay those of v1-v4 and the models stay comparable.

To add or refresh a Roboflow source, on your machine (key in the git-ignored `.env` at the repo root,
`ROBOFLOW_API_KEY=...`):

```bash
py scripts/roboflow_download.py joseph-nelson hard-hat-workers --version 10 --license "Public Domain" --slug safesiteai-hardhat-raw
bash scripts/kaggle.sh publish ../kaggle-data/safesiteai-hardhat-raw
```

The script refuses licenses that are not commercially usable and any output folder inside the repo.
A non-Roboflow source (zip from GitHub, Ultralytics...): unzip it into `../kaggle-data/<slug>/`, add a
`dataset-metadata.json` (copy one from another raw folder), then `bash scripts/kaggle.sh publish`.

## 3. Configure

Top cell of `prepare_ppe_data.ipynb`:

* `PROFILE = "commercial"` (default): only CC BY / CC0 / MIT / Apache / BSD / Public Domain sources, output
  `safesiteai-ppe-data`. `"research"` also accepts `research-only` sources and writes `safesiteai-ppe-data-research`,
  which must **never** be used for a product model.
* `SOURCES`: one entry per source with `input` (Kaggle Dataset slug), `kind` (`coco`, `yolo`, `voc`), `license`,
  `class_map` (original class → `PPE` / `No-PPE`), `person_classes`, `required`. A required source that is missing
  from `/kaggle/input` stops the run; an optional one is skipped. SHWD is listed but `research-only` (images scraped
  from search engines).
* New source = new entry in `SOURCES` + its slug in `kernel-metadata.json` + a row in
  [docs/datasets.md](../../docs/datasets.md) **with the license checked on the source page**.
* `KAGGLE_USERNAME`: used for the `id` in `dataset-metadata.json`.

The notebook prints every original class of every source with where it goes (`PPE`, `No-PPE`, `persons.json`, `dropped`).

## 4. Run

On Kaggle:

```bash
bash scripts/kaggle.sh push ppe
bash scripts/kaggle.sh status ppe
```

Or locally (same code, CPU, a few minutes for ~9k images): set `KAGGLE_INPUT = Path("../kaggle-data")` in the top
cell (do not commit that change) and run the notebook; the output goes to `outputs/` (git-ignored).
`git status`, never commit it). What it does:

1. Checks every source license against `PROFILE`, then loads each source (COCO, YOLO or VOC) from `/kaggle/input`.
2. Prints the original classes with instance / image counts and shows 6 random annotated images.
3. Maps classes with the source's `class_map` to **PPE** (id 1) and **No-PPE** (id 2), person classes to
   `persons.json`, everything else dropped (mapping table in [docs/datasets.md](../../docs/datasets.md#ppe)).
   Boxes are clipped to the image.
4. Removes unreadable files, images left with no PPE / No-PPE box, and duplicates (same bytes or same perceptual hash).
5. Splits by **image group**: Roboflow's augmented copies (`<name>.rf.<hash>.jpg`) share a group and always land in
   the same split. A source that provides train / valid / test keeps its split (groups straddling two splits are
   fixed); otherwise (e.g. ucppe, train / val only) 70 / 15 / 15 with seed 42. Duplicates are also removed across sources. Asserts no group, md5 or perceptual hash appears in two splits.
6. Writes the dataset and prints a Markdown table of the counts (paste it into `docs/datasets.md`).

Output, in `/kaggle/working/safesiteai-ppe-data/`:

| File | Content |
|---|---|
| `ppe_train.json`, `ppe_val.json`, `ppe_test.json` | COCO, categories 1 = PPE, 2 = No-PPE (0 = background in torchvision). `bbox` = `[x, y, w, h]` |
| `persons.json` | COCO, `Person` boxes, same image ids, field `split` (for the association rule, P5) |
| `images/{train,val,test}/` | images, renamed `<source>_<id>.jpg`; `original_file` keeps the old name |
| `stats.json` | images, PPE / No-PPE / persons per split and per source (`by_source`), No-PPE share, what was removed, config and **source licenses** |
| `ATTRIBUTIONS.md` | every source with license, URL and images kept (credit required for CC BY) |
| `dataset-metadata.json` | Kaggle Dataset metadata (`id` = `mtrikii/safesiteai-ppe-data`) |

A warning is printed (and stored in `stats.json`) if No-PPE is under 20 % of the instances.

## 5. Publish the private Kaggle Dataset (once)

Pick one:

**A. From the notebook page (simplest).** Open the finished version > **Output** > **New Dataset** (or
kaggle.com > Datasets > New Dataset > *Notebook Output Files*), title `safesiteai-ppe-data`, keep it **Private**.

**B. CLI on your machine.** Download the output **outside the repo** and create the dataset:

```bash
kaggle kernels output mtrikii/safesiteai-ppe-data-prep -p ../ppe-out
kaggle datasets create -p ../ppe-out/safesiteai-ppe-data --dir-mode zip
```

`--dir-mode zip` is required: without it the CLI skips the `images/` sub-folders. Datasets are **private** by
default (do not pass `--public`). For a rebuild: `kaggle datasets version -p ../ppe-out/safesiteai-ppe-data -m "why" --dir-mode zip`.

**C. From the notebook itself.** Add Kaggle Secrets `KAGGLE_USERNAME` and `KAGGLE_KEY`, set
`PUBLISH_FROM_NOTEBOOK = True`, run again.

Then share it: dataset page > **Settings** > **Sharing** > add Ibrahim and Skandar (Kaggle usernames), and put
`"mtrikii/safesiteai-ppe-data"` in `kaggle/ppe/train/kernel-metadata.json` (`dataset_sources`, already there).

## 6. Training (P3, P16)

The prep kernel must have run with the matching `CLASS_SCHEME` first (`"12class"` for v3; its output is mounted by
the training kernel). Run it again after a change of scheme: `py -m kaggle kernels push -p kaggle/ppe` (CPU).

```bash
py -m kaggle kernels push -p kaggle/ppe/train --accelerator NvidiaTeslaT4   # T4: fast mixed precision, 7 to 10 h
py -m kaggle kernels status mtrikii/safesiteai-ppe-v4b-training
py -m kaggle kernels output mtrikii/safesiteai-ppe-v4b-training -p ../kaggle-out/train-v9 --file-pattern '^(?!last\.pth)'
```

`train_ppe.ipynb` takes its classes from the attached dataset (`DATASET_SLUG`), so the same notebook trains v1
(`safesiteai-ppe-data`), v2 (`safesiteai-ppe4-data`) or v3 (`safesiteai-ppe12-data`). Model v4 reads the v3 data and keeps only
`KEEP_CLASSES` (helmet, vest, no_helmet, no_vest) and the sources not in `EXCLUDE_SOURCES` (ppe102, siabar);
set both to `None` / `()` for v3. Model v4b is v4 with `CAMERA_AUG` reduced to gamma. Settings and results:
[docs/ppe-model.md](../../docs/ppe-model.md).
Outputs:

* `ppe_fasterrcnn_best.pth`: best epoch on val (0.5 · mAP@50 + 0.5 · mean AP50 of the missing-PPE classes), with
  classes, config, run info and `score_threshold`, the highest threshold keeping the val recall of missing PPE
  (classes merged) ≥ 0.90 (chosen on val, never on test).
* `metrics.json`: test metrics at that threshold per class, the same **merged into PPE / No-PPE** (`merged_2class`,
  comparable with v1), at smaller inference sizes (`by_eval_size`), val threshold curve, run config, GPU and CPU
  inference times per size.
* `history.json` and `last.pth` (full training state), written after every epoch.
* `predictions.pt`: raw val / test predictions, for the P4 error analysis without a GPU.
* `loss_curves.png`, `map_curves.png`, `samples/`.

**Time budget.** Training stops at `TIME_BUDGET_H` (10 h). v4 (about 40 min per epoch) fits in one session
(`FIT_ONE_SESSION = True`). The 12 epochs of v3 (78 min each) needed **two sessions**:
with `FIT_ONE_SESSION = False` the learning-rate schedule stays planned over `NUM_EPOCHS`, the first session prints
`NOT FINISHED`, and the second one resumes it (below). Only the second session's model and metrics are final. With
`FIT_ONE_SESSION = True` the notebook trains fewer epochs and stretches the schedule over them.

**Resume a stopped run.** Add the stopped version's output as an input of the notebook (Add Input > Your Work >
`safesiteai-ppe12-training`, that version), set `RESUME_FROM` in the top cell to its `last.pth` (for example
`"/kaggle/input/safesiteai-ppe12-training/last.pth"`; check the mount path in the input panel) and run again:
weights, optimizer, scheduler, history and the best checkpoint come back and training goes on from the next epoch.
Set it back to `None` for a new run.

Note the Kaggle notebook version and the dataset version (`DATASET_VERSION`) in the PR. Do not open the notebook's
`/edit` page during a run: it starts an interactive GPU session that takes the GPU.

**Compare two models** on the same images and labelled classes, with one threshold per class chosen on val (CPU):
`py kaggle/ppe/eval/compare_models.py ../kaggle-out/train-v4 ../kaggle-out/train-v8` (v2 against v4).
`kaggle kernels output` can fail with `MemoryError` on `last.pth` (330 MB): `--file-pattern '^(?!last\.pth)'` skips it.

## 7. Error analysis (P4)

[`eval/ppe_error_analysis.ipynb`](eval/ppe_error_analysis.ipynb) runs on CPU, no GPU and no model: it reads
`predictions.pt` from the training output and the test images. Predictions of a 4-class model are merged into
PPE / No-PPE on load, so the analysis is the same as for v1 (checked: identical output on v1 predictions in both
formats). Locally, with the training output in
`../kaggle-out/train-v3/` and the dataset in `../kaggle-out/local-v3/safesiteai-ppe-data/` (paths in the top cell):

```bash
kaggle kernels output mtrikii/safesiteai-ppe-training -p ../kaggle-out/train-v3
jupyter nbconvert --to notebook --execute kaggle/ppe/eval/ppe_error_analysis.ipynb --output-dir ../kaggle-out/eval-v3
```

It writes `error_analysis.json` and example grids (`fn_*.png`, `fp_*.png`) to `../kaggle-out/eval-v3/`, and prints a
Markdown summary. Results of the current model: [docs/ppe-model.md](../../docs/ppe-model.md).

## Never committed

Images, datasets and weights (`data/`, `datasets/`, `safesiteai-ppe-data/`, `*.pt`, `*.pth`, `weights/`) are
git-ignored. Check before committing: `git status --ignored`.
