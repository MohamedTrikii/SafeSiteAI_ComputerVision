# SafeSiteAI datasets

## Policy: commercially usable sources only

SafeSiteAI must be sellable later, so **every dataset and pretrained model must allow commercial use**.

| Allowed | Not allowed |
|---|---|
| CC0, Public Domain, CC BY 2.0 / 4.0 (credit the source), MIT, Apache 2.0, BSD | CC BY-NC / BY-NC-SA ("non-commercial"), "research only", AGPL / GPL models in a closed product, **no license** (= all rights reserved), images scraped from search engines |

Rules:

1. Check the license **on the source page** before using a dataset (Roboflow Universe: section *Cite this Project* > *License*;
   GitHub: `LICENSE` file). A repository license does not always cover the images: read the README.
2. Write the source, URL and license in the table below **before** training on it.
3. CC BY: keep the attribution in this file, in the Kaggle Dataset description and in the product's credits.
4. Each prepared dataset is published once as a **private** Kaggle Dataset shared with the team.
5. Raw data, images and weights are never committed (`data/`, `datasets/`, `*.pt`, `*.pth` are git-ignored).
6. Not legal advice: before an actual sale, have the final list reviewed by a lawyer.

## Sources

| Module | Source | License (checked at source) | Status |
|---|---|---|---|
| PPE | [Roboflow Universe *Construction Site Safety*](https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety) (`roboflow-universe-projects/construction-site-safety`) | **CC BY 4.0** (project page, checked 2026-12-06) | ✅ allowed, credit required (citation in the PPE section) |
| PPE, persons | [Open Images V7](https://storage.googleapis.com/openimages/web/factsfigures_v7.html): classes *Helmet*, *Person* | annotations CC BY 4.0 (Google), images listed CC BY 2.0 | ✅ allowed (credit; Google does not guarantee each image's license) |
| Fire / smoke | [D-Fire](https://github.com/gaiasd/DFireDataset) | CC0 1.0 for the collection | ✅ allowed **without** its `PublicDataset` images (HPWREN, FESB, FireNet keep their own terms) |
| Phone | Open Images V7: class *Mobile phone* | CC BY 4.0 / CC BY 2.0 | ✅ allowed |
| Cigarette | a Roboflow Universe dataset with a cigarette class | must be CC BY 4.0 / MIT / CC0 | ⏳ to choose |
| Vehicles / forklifts | Roboflow Universe forklift datasets (Open Images has no forklift class) | must be CC BY 4.0 / MIT / CC0 | ⏳ to choose |
| Face ID | team enrollment photos (4 views, written consent) | own data | ✅ with consent; see Face ID below |

**Excluded** (not commercially usable):

| Source | Why |
|---|---|
| SHWD (Safety Helmet Wearing Dataset) | MIT repository, but images scraped from Google / Baidu with no image license |
| SH17 | CC BY-NC-SA 4.0 + Pexels terms, research / education only |
| Construction-Hazard-Detection (models, code) | AGPL-3.0; dataset without a clear license |
| VGGFace2 and models pretrained on it (facenet-pytorch `vggface2` weights) | non-commercial research only |
| Ultralytics YOLO (v5, v8, v11...) | AGPL-3.0 unless a paid license |

## Pretrained models

| Model | License | Note |
|---|---|---|
| torchvision Faster R-CNN (code) | BSD-3 | ✅ used for PPE |
| torchvision COCO-pretrained weights | weights distributed with torchvision (BSD); trained on COCO, whose images come from Flickr under mixed licenses | ⚠️ widely used in industry; list it for the legal review |
| facenet-pytorch (code) | MIT | ✅ code only; its VGGFace2 / CASIA-WebFace weights are research datasets |

## PPE

Notebook: `kaggle/ppe/prepare_ppe_data.ipynb`. It **stops** if `ROBOFLOW_LICENSE` is not in its allowed list.

Mapping (`CLASS_MAP`):

| Original class | SafeSiteAI class | COCO category id |
|---|---|---|
| `Hardhat`, `Safety Vest` | `PPE` | 1 |
| `NO-Hardhat`, `NO-Safety Vest` | `No-PPE` | 2 |
| `Person` | kept separately in `persons.json` (association rule) | n/a |
| anything else (Mask, Safety Cone, machinery, ...) | dropped | n/a |

Category 0 is reserved for the background (torchvision convention).

### Final counts (`safesiteai-ppe-data`)

Roboflow project: `roboflow-universe-projects/construction-site-safety` · version: **30** · License: CC BY 4.0 · built 2026-12-06 by notebook version 4 · Kaggle Datasets (private): raw export [`mtrikii/safesiteai-ppe-raw`](https://www.kaggle.com/datasets/mtrikii/safesiteai-ppe-raw), prepared [`mtrikii/safesiteai-ppe-data`](https://www.kaggle.com/datasets/mtrikii/safesiteai-ppe-data) (version 1)

Citation (required by CC BY 4.0):

```bibtex
@misc{ construction-site-safety_dataset,
  title = { Construction Site Safety Dataset },
  type = { Open Source Dataset },
  author = { Roboflow Universe Projects },
  howpublished = { \url{ https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety } },
  url = { https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety },
  journal = { Roboflow Universe },
  publisher = { Roboflow },
  year = { 2026 },
  month = { jan },
  note = { visited on 2026-12-06 },
}
```

| Split | Images | PPE | No-PPE | No-PPE share | Persons |
|---|---:|---:|---:|---:|---:|
| train | 340 | 704 | 675 | 48.9% | 767 |
| val | 78 | 119 | 168 | 58.5% | 160 |
| test | 55 | 171 | 131 | 43.4% | 168 |
| **total** | 473 | 994 | 974 | 49.5% | 1095 |

From 717 source images: 240 removed (no PPE / No-PPE box), 4 duplicates, 5 degenerate boxes;
1 augmented copy moved to train to avoid leakage. Dropped classes: Safety Cone, Mask, NO-Mask, Gloves, Ladder and
all vehicle classes (Excavator, dump truck, wheel loader, vehicle, machinery, truck, ...).

Notes:
* Balanced (49.5 % No-PPE), but **small** (340 train images): expect overfitting. Next data to add
  (commercial-friendly only): Open Images V7 *Helmet* / *Person*, own site photos.
* The source also contains vehicle boxes (Excavator 166, dump truck 157, wheel loader 127, vehicle 122...),
  usable for vehicle-service (E1), same CC BY 4.0 license.
* Some source images come from public image collections (e.g. PASCAL VOC file names): the CC BY 4.0 license is
  declared by the Roboflow uploader; list it for the legal review before a sale.

Split by image group (Roboflow augmented copies stay together), source split kept when it provides
train / valid / test, else 70 / 15 / 15 (seed 42). If No-PPE is under 20 % of instances, plan class weights,
oversampling, or more CC BY data (Open Images *Helmet* + *Person* heads without helmet).

## Persons

* torchvision detector pretrained on COCO (class `person`) as baseline (see Pretrained models).
* Fine-tuning data: Open Images V7 *Person*, plus site images from the PPE dataset (`persons.json`).

## Vehicles

* Roboflow Universe forklift / construction machinery datasets **with CC BY 4.0, MIT or CC0 only**. Record each one here.
* Target classes for vehicle-service: `forklift`, `machinery`, `vehicle` (to be frozen in E1).

## Fire (innovation I1)

* D-Fire, CC0 1.0: ~21k images, YOLO format, classes `smoke` and `fire`. Use only the images produced by the
  D-Fire authors; drop the `PublicDataset` part (third-party terms). Credit: de Venâncio et al., *Neural Computing
  and Applications*, 2022.

## Phone / cigarette (innovation I2)

* Phone: Open Images V7 *Mobile phone*.
* Cigarette: a Roboflow Universe dataset with a commercial-friendly license, recorded here once chosen.

## Face ID (innovation I3)

* No free pretrained face-recognition model found yet whose training data allows commercial use
  (VGGFace2, CASIA-WebFace and similar are research-only). Before a commercial release: buy a commercial
  face-recognition license, or train / fine-tune only on consented data.
* For the school demo the code (MIT) can be built, but the weights must be swapped before any sale.
* **Team enrollment photos**: 4 views per member (front, left, right, up), taken **with written consent**.
  Photos and embeddings stay off GitHub and off public Kaggle (`services/face-id-service/gallery/` is git-ignored).
  Delete on request. Biometric data: in Tunisia, organic law 2004-63 (INPDP) applies.
