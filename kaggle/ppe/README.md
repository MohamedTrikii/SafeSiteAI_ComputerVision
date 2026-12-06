# Kaggle: PPE module

Owner: Mohamed Triki. Two Kaggle notebooks:

| Folder | Notebook | Kernel | Issues |
|---|---|---|---|
| `kaggle/ppe/` | [`prepare_ppe_data.ipynb`](prepare_ppe_data.ipynb) | `<kaggle-username>/safesiteai-ppe-data-prep` (CPU, internet on) | P1, P2 |
| `kaggle/ppe/train/` | [`train_ppe.ipynb`](train/train_ppe.ipynb) | `<kaggle-username>/safesiteai-ppe-training` (GPU) | P3, P4 |

The data notebook builds the 2-class dataset once and you publish it as the private Kaggle Dataset
**`safesiteai-ppe-data`**. Every training run reads it from `/kaggle/input/safesiteai-ppe-data`.

All commands run from the **repo root** (`safesiteai/`).

> Shortcut for every step below: `scripts/kaggle.sh` (`push`, `status`, `output`, `publish`), see the
> [team guide](../../docs/guide-equipe.md#6-kaggle-entraînement-gpu).

## 1. One-time setup: Kaggle API token

```bash
pip install kaggle
```

1. kaggle.com: avatar > **Settings** > **API** > **Create New Token**. This downloads `kaggle.json`.
2. Move it to `C:\Users\<you>\.kaggle\kaggle.json` (Windows) or `~/.kaggle/kaggle.json` (`chmod 600`).
3. Check: `kaggle kernels list --mine`

`kaggle.json` is git-ignored. **Never** copy it into the repo. Internet in a kernel needs a phone-verified account.

## 2. Configure

* `kaggle/ppe/kernel-metadata.json`: replace `<kaggle-username>`.
* Top cell of `prepare_ppe_data.ipynb`:
  * `ROBOFLOW_WORKSPACE`, `ROBOFLOW_PROJECT`: check them on the dataset's Roboflow Universe page (URL
    `universe.roboflow.com/<workspace>/<project>`). `ROBOFLOW_VERSION = None` takes the latest version.
  * **`ROBOFLOW_LICENSE` (required)**: open the project page on Roboflow Universe, section *Cite this Project*,
    copy the **License** exactly (e.g. `"CC BY 4.0"`). The notebook **stops** unless it is commercially usable
    (CC BY, CC0, MIT, Apache, BSD, Public Domain). Policy: [docs/datasets.md](../../docs/datasets.md).
  * `KAGGLE_USERNAME`: used for the `id` in `dataset-metadata.json`.
* SHWD is **disabled** (`SHWD_DIR = None`): its images were scraped from search engines, not commercially usable.
* Other label names in your dataset version? Extend `CLASS_MAP` (per source). The notebook prints every original
  class with where it goes (`PPE`, `No-PPE`, `persons.json`, `dropped`).

## 3. Roboflow API key: Kaggle Secret

The notebook reads the key with `UserSecretsClient().get_secret("ROBOFLOW_API_KEY")`. It never appears in the code.

1. Roboflow > **Settings** > **API Keys**: copy the private key.
2. Push the notebook once (step 4), then open it on kaggle.com and click **Edit**.
3. **Add-ons** > **Secrets** > **Add a new secret**: label `ROBOFLOW_API_KEY`, value = the key. Tick the checkbox
   so the secret is **attached to this notebook**.
4. **Save Version** (Save & Run All) from the editor, or push again from VS Code.

`Kaggle Secret 'ROBOFLOW_API_KEY' not found` = the secret is not attached to this notebook yet.

## 4. Run

```bash
kaggle kernels push -p kaggle/ppe
kaggle kernels status <kaggle-username>/safesiteai-ppe-data-prep
```

The run takes a few minutes (no GPU needed). What it does:

1. Checks the source license, then downloads the Roboflow export in COCO format (to `/tmp`, so raw data is not in the outputs).
2. Prints the original classes with instance / image counts and shows 6 random annotated images.
3. Maps classes: `Hardhat`, `Safety Vest` → **PPE** (id 1); `NO-Hardhat`, `NO-Safety Vest` → **No-PPE** (id 2); `Person` → `persons.json`; everything else dropped.
   Boxes are clipped to the image.
4. Removes unreadable files, images left with no PPE / No-PPE box, and duplicates (same bytes or same perceptual hash).
5. Splits by **image group**: Roboflow's augmented copies (`<name>.rf.<hash>.jpg`) share a group and always land in
   the same split. A source that provides train / valid / test keeps its split (groups straddling two splits are
   fixed); otherwise 70 / 15 / 15 with seed 42. Asserts no group, md5 or perceptual hash appears in two splits.
6. Writes the dataset and prints a Markdown table of the counts (paste it into `docs/datasets.md`).

Output, in `/kaggle/working/safesiteai-ppe-data/`:

| File | Content |
|---|---|
| `ppe_train.json`, `ppe_val.json`, `ppe_test.json` | COCO, categories 1 = PPE, 2 = No-PPE (0 = background in torchvision). `bbox` = `[x, y, w, h]` |
| `persons.json` | COCO, `Person` boxes, same image ids, field `split` (for the association rule, P5) |
| `images/{train,val,test}/` | images, renamed `<source>_<id>.jpg`; `original_file` keeps the old name |
| `stats.json` | images, PPE / No-PPE / persons per split, No-PPE share, what was removed, config and **source licenses** |
| `dataset-metadata.json` | Kaggle Dataset metadata (`id` = `<user>/safesiteai-ppe-data`) |

A warning is printed (and stored in `stats.json`) if No-PPE is under 20 % of the instances.

## 5. Publish the private Kaggle Dataset (once)

Pick one:

**A. From the notebook page (simplest).** Open the finished version > **Output** > **New Dataset** (or
kaggle.com > Datasets > New Dataset > *Notebook Output Files*), title `safesiteai-ppe-data`, keep it **Private**.

**B. CLI on your machine.** Download the output **outside the repo** and create the dataset:

```bash
kaggle kernels output <kaggle-username>/safesiteai-ppe-data-prep -p ../ppe-out
kaggle datasets create -p ../ppe-out/safesiteai-ppe-data --dir-mode zip
```

`--dir-mode zip` is required: without it the CLI skips the `images/` sub-folders. Datasets are **private** by
default (do not pass `--public`). For a rebuild: `kaggle datasets version -p ../ppe-out/safesiteai-ppe-data -m "why" --dir-mode zip`.

**C. From the notebook itself.** Add Kaggle Secrets `KAGGLE_USERNAME` and `KAGGLE_KEY`, set
`PUBLISH_FROM_NOTEBOOK = True`, run again.

Then share it: dataset page > **Settings** > **Sharing** > add Ibrahim and Skandar (Kaggle usernames), and put
`"<kaggle-username>/safesiteai-ppe-data"` in `kaggle/ppe/train/kernel-metadata.json` (`dataset_sources`, already there).

## 6. Training (P3)

```bash
kaggle kernels push -p kaggle/ppe/train
kaggle kernels output <kaggle-username>/safesiteai-ppe-training -p services/ppe-service/weights
```

`train_ppe.ipynb` still loads Roboflow itself; P3 switches it to `/kaggle/input/safesiteai-ppe-data`.

## Never committed

Images, datasets and weights (`data/`, `datasets/`, `safesiteai-ppe-data/`, `*.pt`, `*.pth`, `weights/`) are
git-ignored. Check before committing: `git status --ignored`.
