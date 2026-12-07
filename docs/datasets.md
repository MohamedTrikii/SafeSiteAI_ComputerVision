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
| PPE | [Hard Hat Workers v10](https://universe.roboflow.com/joseph-nelson/hard-hat-workers) (Northeastern University China) | **Public Domain** (project page and export README, checked 2026-12-06) | ✅ allowed |
| PPE | [PPE-Unified v1.1](https://www.kaggle.com/datasets/quocdatlam/ppe-unified-v1fix-v11) (Kaggle `quocdatlam/ppe-unified-v1fix-v11`), merge of 3 Roboflow Universe exports | **CC BY 4.0** (Kaggle license field and README, each source CC BY 4.0, checked 2026-12-06) | ✅ allowed, credit the dataset and its 3 sources |
| PPE, forklift | [Ultralytics Construction-PPE](https://docs.ultralytics.com/datasets/detect/construction-ppe) | **CC BY 4.0** (released by Ultralytics, LICENSE.txt in the archive) | ✅ allowed, credit Ultralytics |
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

Notebook: `kaggle/ppe/prepare_ppe_data.ipynb`. Sources are declared in `SOURCES` (format, license, class mapping);
`PROFILE = "commercial"` keeps only commercially usable licenses, `"research"` also allows research-only sources and
writes a separate dataset (`safesiteai-ppe-data-research`). The notebook stops if a required source has a license
outside its profile.

Mapping:

| Source | → `PPE` (id 1) | → `No-PPE` (id 2) | → `persons.json` | Dropped |
|---|---|---|---|---|
| Construction Site Safety (css) | `Hardhat`, `Safety Vest` | `NO-Hardhat`, `NO-Safety Vest` | `Person` | Mask, Gloves, Safety Cone, Ladder, vehicles... |
| Hard Hat Workers (hhw) | `helmet` | `head` (head without hard hat) | `person` | |
| Ultralytics Construction-PPE (ucppe) | `helmet`, `vest` | `no_helmet`, `no_vest` | `Person` | gloves, boots, goggles (+ no_*), forklift |
| PPE-Unified v1.1 (ppeu), folder `v1.1/` only | `helmet`, `vest` | `no_helmet`, `no_vest` | (no person class) | gloves, goggles, boots, mask (+ no_*) |

Category 0 is reserved for the background (torchvision convention).

### Final counts (`safesiteai-ppe-data`, profile commercial)

Built 2026-12-07 from 4 sources (14,432 images kept out of 26,703). Raw sources:
[`mtrikii/safesiteai-ppe-raw`](https://www.kaggle.com/datasets/mtrikii/safesiteai-ppe-raw) (css v30),
`mtrikii/safesiteai-hardhat-raw` (hhw v10), `mtrikii/safesiteai-ultralytics-ppe-raw` (ucppe), all private, and the public
[`quocdatlam/ppe-unified-v1fix-v11`](https://www.kaggle.com/datasets/quocdatlam/ppe-unified-v1fix-v11) (ppeu, folder `v1.1/`).
Version 2 of [`mtrikii/safesiteai-ppe-data`](https://www.kaggle.com/datasets/mtrikii/safesiteai-ppe-data) holds the table below
(published 2026-12-07). Version 1 (2026-12-06) had the first 3 sources only (8,390 images).

| Split | Images | PPE | No-PPE | No-PPE share | Persons |
|---|---:|---:|---:|---:|---:|
| train | 9998 | 25434 | 10166 | 28.6% | 2897 |
| val | 2868 | 6964 | 2722 | 28.1% | 599 |
| test | 1566 | 4417 | 1634 | 27.0% | 627 |
| **total** | 14432 | 36815 | 14522 | 28.3% | 4123 |

| Source | License | Images | PPE | No-PPE | Persons |
|---|---|---:|---:|---:|---:|
| Construction Site Safety v30 | CC BY 4.0 | 472 | 994 | 973 | 1093 |
| Hard Hat Workers v10 | Public Domain | 6883 | 19374 | 6593 | 593 |
| Ultralytics Construction-PPE | CC BY 4.0 | 990 | 3392 | 1380 | 2437 |
| PPE-Unified v1.1 | CC BY 4.0 | 6087 | 13055 | 5576 | 0 |

Removed: 9,410 images without any PPE / No-PPE box (mostly PPE-Unified images with gloves, goggles, boots or masks
only), 2,861 duplicates (same bytes or perceptual hash, also across sources), 5 degenerate boxes. Splits: css, hhw and
ppeu keep their own train / valid / test (1 css image moved to fix group leakage); ucppe (train / val only) is
re-split 70 / 15 / 15 by image group (seed 42). No group, md5 or perceptual hash appears in two splits.

Notes:
* Hard Hat Workers (48 % of images) has **helmets only, no vests**: vest / no-vest come from css, ucppe and ppeu.
  Watch per-source metrics (`images[].source` in the COCO files) during evaluation (P4).
* `persons.json` is sparse (hhw 593 persons for 6883 images, none in ppeu): the association rule (P5) must also work
  from person-service detections.
* Construction Site Safety contains some images from public collections (PASCAL VOC file names): its CC BY 4.0
  license is declared by the Roboflow uploader; list it for the legal review before a sale. Same check for PPE-Unified,
  a merge of 3 Roboflow Universe CC BY 4.0 exports.
* css also has vehicle boxes (Excavator 166, dump truck 157, wheel loader 127...) and ucppe has 348 `forklift`
  boxes: usable for vehicle-service (E1), same licenses.
* `ATTRIBUTIONS.md` in the Kaggle Dataset lists every source with its license and URL.

Citations:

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

* Hard Hat Workers: Northeastern University - China, via Roboflow
  (https://universe.roboflow.com/joseph-nelson/hard-hat-workers), Public Domain.
* Construction-PPE: Ultralytics (https://docs.ultralytics.com/datasets/detect/construction-ppe), CC BY 4.0.
* PPE-Unified v1.1: quocdatlam on Kaggle (https://www.kaggle.com/datasets/quocdatlam/ppe-unified-v1fix-v11), merge of 3
  Roboflow Universe exports, CC BY 4.0.

### Other datasets checked (2026-12-06, license read through the Kaggle API)

| Dataset | Images | Classes | License | Decision |
|---|---:|---|---|---|
| Kaggle `ndomalau/personal-protective-equipment-ppe-dataset` | 4,060 | helmet, no_helmet, vest, no_vest, person | CC BY 4.0 | candidate: origin not stated, check before adding |
| Kaggle `adilshamim8/safety-vests-detection-dataset` | 3,897 | Safety Vest, No Safety Vest | CC BY 4.0 | candidate for vests (from a Roboflow "Safety Vests" project) |
| Kaggle `maryamborzoo/safety-helmet-and-vest` | 1,754 | helmet, vest | Apache 2.0 | low value (no No-PPE class), origin not stated |
| Kaggle `andrewmvd/hard-hat-detection` | 5,000 | helmet, head, person | Public Domain | duplicate of Hard Hat Workers, not needed |
| Kaggle `muhammetzahitaydn/hardhat-vest-dataset-v3` | 23,673 | helmet, vest, head | CC0 on Kaggle | ❌ contains SHWD (scraped images): the CC0 label does not clear them |
| Kaggle `waquarahmed1/ppe-dataset` | | helmet, mask, vest, boots, glove | CC BY-SA 4.0 | ❌ share-alike, avoid in a product |
| Kaggle `simuletic/cctv-ppe-compliance-detection-dataset` | | PPE | CC BY-NC 4.0 | ❌ non-commercial |
| Kaggle `trainingdatapro/helmet-detection` | | helmet | CC BY-NC-ND 4.0 | ❌ non-commercial |
| Kaggle `johnsyin97/hardhat-and-safety-vest-image-for-object-detection` | | helmet, vest | Unknown | ❌ no license |
| Figshare CHVG (doi 10.6084/m9.figshare.19625166.v1) | | colored hard hats, vests | none in the Figshare API | ❌ until the authors state a license |
| Mendeley *Dataset of Personal Protective Equipment* (Data in Brief) | 2,286 | helmets, reflective vests | CC BY 4.0 claimed | to check by hand (page not readable automatically) |
| CHV, Pictor-PPE, GDUT-HWD (GitHub) | | helmets, vests | no license on the original repos | research profile only, or ask the authors |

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
