# Third-party notices

SafeSiteAI uses the third-party software, data and pretrained weights listed below. Each is licensed under its own
terms, which apply in addition to the SafeSiteAI [LICENSE](LICENSE). Licenses were read from the installed package
metadata (software) and from the source pages (data) on 2026-12-08.

> Draft for legal review. Before a release: regenerate the software list for the exact versions shipped, including
> transitive dependencies (for example `pip install pip-licenses && pip-licenses --format=markdown --with-urls`
> inside each service image), and ship the full license texts with the product.

## Software

Direct dependencies of the services and the dashboard (`services/*/requirements.txt`, `dashboard/requirements.txt`).

| Package | License | Project |
|---|---|---|
| PyTorch (`torch`) | BSD-3-Clause | https://pytorch.org |
| torchvision | BSD-3-Clause | https://github.com/pytorch/vision |
| FastAPI | MIT | https://github.com/fastapi/fastapi |
| Starlette (FastAPI dependency) | BSD-3-Clause | https://github.com/encode/starlette |
| Uvicorn | BSD-3-Clause | https://github.com/encode/uvicorn |
| Pydantic, pydantic-core | MIT | https://github.com/pydantic/pydantic |
| python-multipart | Apache-2.0 | https://github.com/Kludex/python-multipart |
| Pillow | MIT-CMU (HPND) | https://github.com/python-pillow/Pillow |
| NumPy | BSD-3-Clause | https://numpy.org |
| HTTPX | BSD-3-Clause | https://github.com/encode/httpx |
| Requests | Apache-2.0 | https://github.com/psf/requests |
| Shapely | BSD-3-Clause | https://github.com/shapely/shapely |
| Streamlit | Apache-2.0 | https://github.com/streamlit/streamlit |

Training and evaluation only (Kaggle notebooks, not shipped in the services): torchmetrics (Apache-2.0),
pycocotools (BSD-2-Clause), matplotlib (Matplotlib License, PSF-based), Jupyter / nbconvert (BSD-3-Clause).

Apache-2.0 components: keep their `NOTICE` files, if any, with the distributed product.

**Not used, on purpose:** Ultralytics YOLO and other AGPL-3.0 / GPL models, which would require publishing the whole
product's source code or buying a commercial license (see [docs/datasets.md](docs/datasets.md)). Every module must
keep to this rule.

## Pretrained weights

| Weights | License | Note |
|---|---|---|
| torchvision `fasterrcnn_resnet50_fpn_v2`, COCO-pretrained (`FasterRCNN_ResNet50_FPN_V2_Weights.COCO_V1`), starting point of the PPE model | distributed with torchvision (BSD-3-Clause) | trained on COCO, whose annotations are CC BY 4.0 and whose images come from Flickr under mixed licenses: listed for the legal review |

## Data used to train the PPE model

Kaggle Dataset `mtrikii/safesiteai-ppe-data` v2 (private), 14,432 images. The annotations were remapped to two
classes (PPE / No-PPE); the images were renamed, not modified. CC BY 4.0 requires this credit:

| Source | Author | License | Images | URL |
|---|---|---|---:|---|
| Construction Site Safety v30 | Roboflow Universe Projects | CC BY 4.0 | 472 | https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety |
| Hard Hat Workers v10 | Northeastern University - China, via Roboflow | Public Domain | 6,883 | https://universe.roboflow.com/joseph-nelson/hard-hat-workers |
| Construction-PPE | Ultralytics | CC BY 4.0 | 990 | https://docs.ultralytics.com/datasets/detect/construction-ppe |
| PPE-Unified v1.1 | quocdatlam (Kaggle), merge of 3 Roboflow Universe exports, each CC BY 4.0 | CC BY 4.0 | 6,087 | https://www.kaggle.com/datasets/quocdatlam/ppe-unified-v1fix-v11 |

License texts: CC BY 4.0 https://creativecommons.org/licenses/by/4.0/legalcode.

Open points for the legal review (details in [docs/datasets.md](docs/datasets.md)):

* Construction Site Safety contains images from public collections (PASCAL VOC file names); its CC BY 4.0 license is
  declared by the Roboflow uploader.
* PPE-Unified: list its 3 Roboflow sources and their authors in this table, from the dataset's README.
* The images show identifiable people: training data are not shipped with the product, only the model weights.

## Other modules

Each module owner adds here the software, weights and data their module uses, with the license checked at the
source, before the module is merged into `main`.
