# SafeSiteAI datasets

**Rule: each prepared dataset is published once as a private Kaggle Dataset shared with the team.**
Training notebooks read it from `/kaggle/input/<slug>`; nobody re-downloads or re-maps raw data on their own.
Raw data, images and weights are never committed (`data/`, `datasets/`, `*.pt`, `*.pth` are git-ignored).

| Module | Sources | Prepared Kaggle Dataset (private) | Owner |
|---|---|---|---|
| PPE | Roboflow Construction Site Safety / Construction-Hazard-Detection, optional SHWD | `safesiteai-ppe-data` | Mohamed Triki |
| Persons | COCO pretrained weights + SH17 | `safesiteai-person-data` | Skandar Souissi |
| Vehicles | Roboflow forklift datasets + Construction-Hazard-Detection machinery / vehicle | `safesiteai-vehicle-data` | Ibrahim Ben Abdallah |
| Fire (innovation) | D-Fire | `safesiteai-fire-data` | unassigned |
| Phone / cigarette (innovation) | Roboflow phone + cigarette dataset | `safesiteai-behavior-data` | unassigned |
| Face ID (innovation) | facenet-pytorch pretrained + team enrollment photos | none (private, local only) | unassigned |

Check each source's license before publishing a derived dataset; keep the Kaggle dataset **private**.

## PPE

* **Roboflow Construction Site Safety** (Roboflow Universe, `roboflow-universe-projects/construction-site-safety`)
  or the dataset of **Construction-Hazard-Detection** (GitHub `yihong1120/Construction-Hazard-Detection`).
  Classes used: `Hardhat`, `NO-Hardhat`, `Safety Vest`, `NO-Safety Vest`, `Person`. Downloaded in COCO format
  with the `roboflow` package; API key in Kaggle Secret `ROBOFLOW_API_KEY`.
* **SHWD** (Safety Helmet Wearing Dataset, GitHub `njvisionpower/Safety-Helmet-Wearing-Dataset`), optional,
  Pascal VOC, classes `hat` and `person` (= bare head). Attached to the notebook as a Kaggle input.

Mapping (`kaggle/ppe/prepare_ppe_data.ipynb`, `CLASS_MAP`):

| Original class | SafeSiteAI class | COCO category id |
|---|---|---|
| `Hardhat`, `Safety Vest`, SHWD `hat` | `PPE` | 1 |
| `NO-Hardhat`, `NO-Safety Vest`, SHWD `person` (head) | `No-PPE` | 2 |
| `Person` | kept separately in `persons.json` (association rule) | n/a |
| anything else (Mask, Safety Cone, machinery, ...) | dropped | n/a |

Category 0 is reserved for the background (torchvision convention).

### Final counts (`safesiteai-ppe-data`)

> **TODO (P2): not filled yet.** Paste the table printed at the end of section 7 of `prepare_ppe_data.ipynb`
> (also in `stats.json`) and write the Roboflow version and the Kaggle Dataset version used.

Roboflow version: `?` · SHWD: `yes / no` · Kaggle Dataset version: `?`

| Split | Images | PPE | No-PPE | No-PPE share | Persons |
|---|---:|---:|---:|---:|---:|
| train | | | | | |
| val | | | | | |
| test | | | | | |
| **total** | | | | | |

Split by image group (Roboflow augmented copies stay together), source split kept when it provides
train / valid / test, else 70 / 15 / 15 (seed 42). If No-PPE is under 20 % of instances, plan class weights,
oversampling or SHWD.

## Persons

* **COCO** pretrained detector weights (torchvision / Ultralytics), class `person`: baseline with no training.
* **SH17** (Kaggle, "SH17 dataset for PPE detection"): fine-tuning on the `Person` class only, for site imagery.

## Vehicles

* **Roboflow forklift datasets** (Roboflow Universe, search "forklift"; pick one with a clear license and > 1k images).
* **Construction-Hazard-Detection** classes `machinery` and `vehicle`.
* Target classes for vehicle-service: `forklift`, `machinery`, `vehicle` (to be frozen in E1).

## Fire (innovation I1)

* **D-Fire** (GitHub `gaiasd/DFireDataset`): ~21k images, YOLO format, classes `smoke` and `fire`.

## Phone / cigarette (innovation I2)

* A **Roboflow Universe** dataset with both `phone` and `cigarette` classes (smoking + phone-use detection).
  Record the exact workspace / project / version in `kaggle/behavior/README.md` once chosen.

## Face ID (innovation I3)

* **facenet-pytorch** pretrained (`InceptionResnetV1(pretrained="vggface2")`), frozen, plus MTCNN for face detection.
* **Team enrollment photos**: 4 views per member (front, left, right, up), taken **with written consent**.
  Photos and embeddings stay off GitHub and off public Kaggle; store only the embedding gallery, mounted into
  face-id-service (`services/face-id-service/gallery/`, git-ignored). Delete on request.
