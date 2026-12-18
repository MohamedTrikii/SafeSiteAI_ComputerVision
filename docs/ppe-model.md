# PPE model: results and error analysis

Owner: Mohamed Triki. Issues: P3 (#7, training), P4 (#8, evaluation), P16 (#17, model v2).

> **Current model: v2** (4 classes, trained 2026-12-15), see [Model v2: results](#model-v2-results). It passes the
> deployment rule against v1 on the same test images (No-PPE recall 0.883 against 0.878, precision 0.698 against
> 0.672) and tells which item is missing. The sections below, up to "Model v2", are model v1, kept for the comparison.

## Summary (model v1)

| Key figure (test set, 1,566 unseen images) | Value | In practice |
|---|---:|---|
| **No-PPE recall** | **87.8 %** | of 10 workers without a helmet or vest, 9 are flagged, 1 is missed |
| PPE recall | 94.8 % | of 10 helmets or vests worn, 9 to 10 are found |
| No-PPE precision | 67.2 % | about 1 alert in 3 is false (a lower bound: many are unlabelled real cases) |
| mAP@50 / mAP@50:95 | 0.890 / 0.522 | standard detection scores, both classes |
| GPU inference (T4) | 157 ms / image | about 6 images per second |
| CPU inference (4 cores) | 3.4 s / image | too slow for live video on CPU: to address in ppe-service (P5) |

**Verdict:** good enough to power ppe-service. The model is reliable on clear, normally lit, medium-sized workers
(No-PPE recall 0.91–0.92) and weaker on **far-away (small), dark, crowded or border-cut** workers (0.77–0.83) and
on images that look unlike the training data (one source drops to 0.39). It must not be the only safeguard for
those cases: the person association (P5) and camera placement matter.

![Validation mAP per epoch](img/ppe/v3-map-curves.png)

## Model

| | |
|---|---|
| Architecture | torchvision `fasterrcnn_resnet50_fpn_v2`, COCO-pretrained, new head: background, `PPE`, `No-PPE` |
| Data | [`mtrikii/safesiteai-ppe-data`](https://www.kaggle.com/datasets/mtrikii/safesiteai-ppe-data) **v2**: 14,432 images, 4 sources (see [datasets](datasets.md#ppe)) |
| Training | Kaggle notebook `mtrikii/safesiteai-ppe-training` **version 3**, Tesla T4, torch 2.11, 10 epochs (3.7 h) |
| Settings | SGD lr 0.01, batch 4, warmup + cosine, AMP, images resized to 640 (max 1024), flip / colour / scale augmentation |
| Checkpoint | `ppe_fasterrcnn_best.pth`, epoch 8, chosen on val (0.5 · mAP@50 + 0.5 · AP50 No-PPE) |
| Operating threshold | **0.30**, chosen on val: highest score threshold keeping val No-PPE recall ≥ 0.90 (stored in the checkpoint as `score_threshold`) |
| Curves | [training losses](img/ppe/v3-loss-curves.png), [validation mAP](img/ppe/v3-map-curves.png) |

Weights are not in git: download them with
`kaggle kernels output mtrikii/safesiteai-ppe-training -p services/ppe-service/weights` (git-ignored folder).

## Test results (1,566 images, never used for training or for any choice)

IoU 0.5, score ≥ 0.30.

| Class | AP50 | AP50:95 | Precision | Recall | TP | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|
| PPE | 0.930 | 0.553 | 0.796 | 0.948 | 4188 | 1071 | 229 |
| **No-PPE** | 0.850 | 0.490 | 0.672 | **0.878** | 1435 | 699 | 199 |
| **All** | mAP@50 **0.890** | mAP@50:95 **0.522** | | | | | |

On val the same threshold gives No-PPE recall 0.902 / precision 0.694; on test recall drops to 0.878 (normal
val / test gap): about **1 missed No-PPE in 8**, and about **1 No-PPE alert in 3 is false**.

Test No-PPE recall by threshold (report only, the threshold is not chosen here): 0.3 → 0.878, 0.4 → 0.869,
0.5 → 0.860, 0.6 → 0.849, 0.7 → 0.838.

Inference, batch 1, fp32: **157 ms / image on a T4** (6.4 img/s); 3.4 s / image on Kaggle's 4 CPU cores
(indicative only, measure on the target machine in P5).

## Error analysis (No-PPE, test)

Notebook: [`kaggle/ppe/eval/ppe_error_analysis.ipynb`](../kaggle/ppe/eval/ppe_error_analysis.ipynb), CPU only, from
`predictions.pt` of the training run. Example grids (`fn_*.png`, `fp_*.png`) are written next to
`error_analysis.json`, outside the repo.

### Why the 199 No-PPE are missed

| Cause | Count | Share | Meaning |
|---|---:|---:|---|
| not detected | 82 | 41 % | no No-PPE box near it, at any score |
| found, score under threshold | 48 | 24 % | a No-PPE box with IoU ≥ 0.5 exists but scores < 0.30 |
| badly placed | 46 | 23 % | a No-PPE box over 0.30 overlaps it with IoU 0.1–0.5 |
| confused (other class) | 23 | 12 % | predicted as PPE |

### No-PPE recall by group

| Group | Boxes | Recall |
|---|---:|---:|
| head-like box (missing helmet) | 1003 | 0.888 |
| body-like box, height / width ≥ 1.4 (missing vest) | 631 | 0.862 |
| small (√area < 32 px) | 544 | **0.829** |
| medium (32–96 px) | 799 | 0.924 |
| large (> 96 px) | 291 | 0.845 |
| dark box (mean luminance < 70) | 321 | **0.766** |
| bright box (> 185) | 36 | 0.694 |
| normal light | 1277 | 0.912 |
| cut by the image border | 82 | 0.756 |
| crowded image (> 10 boxes) | 406 | 0.805 |
| occluded (≥ 30 % covered by another box) | 96 | 0.865 |

| Source | No-PPE boxes | Recall | Precision |
|---|---:|---:|---:|
| Hard Hat Workers (hhw) | 725 | 0.981 | 0.798 |
| PPE-Unified (ppeu) | 555 | 0.885 | 0.618 |
| Ultralytics Construction-PPE (ucppe) | 223 | 0.816 | 0.511 |
| Construction Site Safety (css) | 131 | **0.389** | 0.554 |

### The 699 No-PPE false alarms

| Cause | Count | Share |
|---|---:|---:|
| background (no labelled box nearby) | 452 | 65 % |
| badly placed (IoU 0.1–0.5 with a No-PPE box) | 170 | 24 % |
| confused with a PPE box | 62 | 9 % |
| duplicate | 15 | 2 % |

### Findings

1. **Many "background" false alarms are real but unlabelled.** The example grid shows bare heads and torsos without a
   vest that have no box. Hard Hat Workers only labels heads (never vests), and the other sources are not exhaustive.
   The real precision is higher than 0.67; it cannot be measured without relabelling a sample.
2. **Construction Site Safety is the weak source** (No-PPE recall 0.39, PPE recall 0.64). Its images are small
   (416 px), heavily augmented by Roboflow (mosaics, pixelation, black squares) and it is only 3 % of the training set.
   Only 55 test images, but it shows the model drops on images that look different from the training data: the same
   can happen on a new site's cameras.
3. **Small, dark, crowded and border-cut boxes** are the main recall losses (0.77–0.83 against 0.91–0.92 for normal
   ones). These are the far-away and badly lit workers of a real site.
4. **Missing vest is a bit harder than missing helmet** (0.862 against 0.888). Both are merged in `No-PPE`; the
   original class (`no_helmet` / `no_vest`) is not kept in the dataset, so the split above uses box shape as a proxy.
5. 24 % of misses have the right box with a score under 0.30: lowering the threshold would recover some of them
   at the cost of more false alarms (see the val curve in `metrics.json` > `val_threshold_curve`).
6. Occlusion (as measured by box overlap) costs little (0.865). Lighting and occlusion are pixel / box proxies, not
   labels: check the grids before quoting them.

### Next steps

* ppe-service (P5): use `score_threshold` from the checkpoint; the person association can mark a person with no PPE
  detection at all as `to_verify` instead of `compliant`, which covers part of the "not detected" cases.
* Data (next dataset version): keep the original class in the COCO files (`no_helmet` / `no_vest`), relabel a sample
  of the background false alarms to measure the true precision, add darker and far-away images.
* Model (if recall must go up): higher input size for small heads (`IMG_MIN_SIZE` 800), more epochs (val mAP@50:95
  was still rising slightly at epoch 10, mAP@50 flat), brightness augmentation.

## Model v2

Issue P16 (#17). Same images, same split and same test set as v1; trained with the commands in
[kaggle/ppe/README.md](../kaggle/ppe/README.md#6-training-p3-p16).

### Settings: what changed and why

| | v1 (results above) | v2 | Why |
|---|---|---|---|
| Classes | PPE, No-PPE | **helmet, vest, no_helmet, no_vest** | ppe-service can require a helmet *and* a vest (`PPE_REQUIRED`) |
| Images and split | 14,432, 4 sources | **the same** (checked box by box) | fair comparison on the same test images |
| Inference size | 640 (max 1024) | **800** (max 1333) | small (far-away) heads: recall 0.83 against 0.92 for medium ones |
| Training sizes | 640 | **random 640 to 960 per batch** | scale robustness; also lets ppe-service run at 640 on CPU |
| Sampling | uniform | **repeat factor sampling** (LVIS, t = 0.3) | vest and no_vest are in few images (12 % and 8 % of train images on 3 sources) |
| Colour jitter | brightness / contrast 0.25 | **0.4** | dark boxes: recall 0.77 |
| Epochs | 10 | **12**, validation from epoch 6 | val mAP@50:95 still rising at epoch 10; no GPU time spent validating early epochs |
| Best checkpoint | 0.5 · mAP@50 + 0.5 · AP50 No-PPE | 0.5 · mAP@50 + 0.5 · mean AP50 (no_helmet, no_vest) | same idea, per missing item |
| Threshold | val No-PPE recall ≥ 0.90 | same rule on no_helmet + no_vest merged | comparable with v1 |
| Extra outputs | | metrics merged into PPE / No-PPE, test and CPU time at 640 | v1 comparison, choice of the ppe-service input size |

If the planned epochs do not fit in 9 h, the run trains fewer and stretches the cosine schedule over them; a stopped
run can be resumed from its `last.pth` ([how](../kaggle/ppe/README.md#6-training-p3-p16)).

**Anchors kept at the torchvision default, checked on our boxes.** The FPN anchors are one size per level
(32, 64, 128, 256, 512 px on P2 to P6) × 3 ratios h/w (0.5, 1, 2), so 3 anchors per position. On the train boxes
resized to 800 px (35,600 boxes), √(area) is 29 px at the 5th percentile, 80 px median and 286 px at the 95th, and
the ratio h/w is 0.88 / 1.25 / 1.92 (10th / median / 90th): the default sizes and ratios cover them. Only 6 % of the
boxes are under 32 px, so smaller anchors (16 px) would change little and would no longer match the COCO-pretrained RPN.

**Model v3 changes this.** Its new missing-item boxes are small: at 800 px (local prep with three of the sources,
2026-12-15) the median √(area) is 25 px for `no_goggles` and 32 px for `no_mask`, and 73 % of `no_goggles`, 49 % of
`no_mask` and 41 % of `no_gloves` boxes are under 32 px (helmet: 5 %). The v3 training therefore uses two sizes per
level, (16, 32) on P2 up to (256, 512) on P6, × the same 3 ratios: 6 anchors per position. The pretrained RPN conv is
kept and each new anchor's 1×1 output starts from the pretrained one of its ratio. The sizes are stored in the
checkpoint (`config.anchor_sizes`), and ppe-service rebuilds the same anchors before loading the weights.

**Deployment rule** (set before training): v2 replaces v1 in ppe-service only if, on the same test images, its merged
No-PPE recall is at least v1's (0.878) and its precision is not lower.

### Model v2: results

| | |
|---|---|
| Training | Kaggle notebook `mtrikii/safesiteai-ppe4-training` **version 2**, Tesla T4, 36 min / epoch: 12 planned epochs did not fit in 9 h, so **11 epochs** with the cosine schedule stretched to end at its floor (7 h in all) |
| Checkpoint | epoch **10** (val mAP@50 0.842, mAP@50:95 0.549); validation flat from epoch 8 |
| Operating threshold | **0.40**, chosen on val with the same rule as v1 (val missing-PPE recall ≥ 0.90) |
| Curves | [training losses](img/ppe/v4-loss-curves.png), [validation mAP](img/ppe/v4-map-curves.png) |

![Validation mAP per epoch, model v2](img/ppe/v4-map-curves.png)

**Against v1, same 1,566 test images, classes merged into PPE / No-PPE** (IoU 0.5, each model at its own threshold):

| | v1 | v2 |
|---|---:|---:|
| **No-PPE recall** | 0.878 | **0.883** |
| **No-PPE precision** | 0.672 | **0.698** |
| No-PPE missed / false alarms | 199 / 699 | **191 / 623** |
| PPE recall / precision | 0.948 / 0.796 | 0.944 / **0.830** |
| mAP@50 / mAP@50:95 | 0.890 / 0.522 | **0.893 / 0.531** |
| No-PPE recall at score 0.3 / 0.5 / 0.7 (report only) | 0.878 / 0.860 / 0.838 | 0.889 / 0.874 / 0.849 |

The rule is met: **v2 is the ppe-service model.** The gain is small on the merged classes; the real gain is that v2
says *which* item is missing.

**Per class (test, score ≥ 0.40):**

| Class | AP50 | AP50:95 | Precision | Recall | TP | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|
| helmet | 0.937 | 0.563 | 0.841 | 0.953 | 3539 | 670 | 174 |
| vest | 0.898 | 0.620 | 0.774 | 0.898 | 632 | 185 | 72 |
| **no_helmet** | 0.909 | 0.537 | 0.785 | **0.939** | 1223 | 335 | 80 |
| **no_vest** | **0.553** | 0.284 | **0.433** | **0.665** | 220 | 288 | 111 |
| **All** | mAP@50 **0.824** | mAP@50:95 **0.501** | | | | | |

**Error analysis, v1 → v2** (same notebook, No-PPE recall by group): small boxes 0.829 → 0.844, dark boxes
0.766 → 0.785, border-cut 0.756 → 0.780, Construction Site Safety 0.389 → 0.427, Ultralytics Construction-PPE
0.816 → 0.839 with its false alarms halved (174 → 87). Misses with the right box under the threshold drop from 48 to 39.
The v2 changes aimed at these groups and they improve, but only by 1 to 4 points: they remain the weak cases.

**Inference, batch 1, fp32:** 259 ms / image on a T4 (v1: 157 ms) and 4.4 s on Kaggle's 4 CPU cores (v1: 3.4 s),
because the input is 800 px. At `PPE_MIN_SIZE=640` the CPU time drops to 3.1 s with No-PPE recall 0.881 but precision
0.654: keep 800 unless the CPU is too slow.

**Known limit: `no_vest`** (recall 0.665, precision 0.433). Hard Hat Workers (about half of the images) labels heads
only, never vests, so its visible vests and bare torsos are trained as background. A missing helmet is reliable
(0.939); a missing vest is not yet. Fix in the data, not the model: label vests on a sample of Hard Hat Workers images
or drop vest training on that source.
