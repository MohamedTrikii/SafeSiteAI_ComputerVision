# PPE model: results and error analysis

Owner: Mohamed Triki. Issues: P3 (#7, training), P4 (#8, evaluation), P16 (#17, model v2), P17 (model v3).

> **Current model: v2** (4 classes, trained 2026-12-15), see [Model v2: results](#model-v2-results). It passes the
> deployment rule against v1 on the same test images (No-PPE recall 0.883 against 0.878, precision 0.698 against
> 0.672) and tells which item is missing. Model v3 (six items) is fully trained but not deployed: it misses more bare heads
> than v2, see [Model v3: run 2](#model-v3-run-2). Model v4 (4 classes, trained like v3) does not pass the rule either: 28 more
> bare heads missed, see [Model v4: results](#model-v4-results). Model v4b (v4 without blur / noise / JPEG augmentation)
> fails it too: 0.908 bare-head recall, see [Model v4b: results](#model-v4b-results). The sections below, up to "Model v2", are model v1, kept for the comparison.

## Overview: four models, six training runs

Decisions of 2026-12-20 to 2026-12-22: **v2 stays the production model** (ppe-service), neither v4 nor v4b replaces it. v3 is kept as the six-item model for demos
and as the base of the next version. Details and per-class tables are in the sections that follow.

### What was trained

| Run | Kaggle notebook | Classes | Data (images, sources) | Epochs, GPU time (T4) | Outcome |
|---|---|---|---|---|---|
| v1 | `safesiteai-ppe-training` v3 | 2: PPE, No-PPE | 14,432, 4 | 10, 3.7 h | first model, replaced by v2 |
| v2 | `safesiteai-ppe4-training` v2 | 4: helmet, vest, each worn / missing | 14,432, 4 (same split as v1) | 11, 7 h | **in production** |
| v3 run 1 | `safesiteai-ppe12-training` v1 | 12: six items, worn / missing | 29,730, 6 | 6 of 12 (time limit), about 8 h | stopped short; revealed label errors |
| v3 run 2 | `safesiteai-ppe12-training` v2 + `-s2` | 12 | 26,550, 6 (labels fixed) | 12, 15.1 h in two sessions | complete, not deployed |
| v4 | `safesiteai-ppe-v4-training` v1 | 4, as v2 | 14,429, 4 (v3 data, without ppe102 / siabar) | 12, 6.7 h | complete, not deployed (bare heads) |
| v4b | `safesiteai-ppe-v4b-training` v1 | 4, as v2 | same as v4 | 12, 6.8 h | complete, not deployed (bare heads) |

### What each version changed, and why

| Version | Change | Cause (finding of the previous run) |
|---|---|---|
| v2 | 4 classes instead of PPE / No-PPE | the site manager must know *which* item is missing; ppe-service can then require helmet and vest |
| v2 | inference at 800 px, training at random 640–960 px | v1 missed far-away workers: recall 0.83 on small boxes against 0.92 on medium ones |
| v2 | repeat factor sampling | vest and missing vest are in few images (8–12 % of train images) |
| v2 | stronger colour jitter | v1 missed dark scenes: recall 0.77 on dark boxes |
| v3 | gloves, goggles, boots, mask added (12 classes), 2 new sources | product goal: full PPE check, not only helmet and vest |
| v3 | federated loss (an image teaches only the classes its source labels) | sources label different items: Hard Hat Workers never labels vests, which made v2 weak on `no_vest` |
| v3 | smaller anchors (16 px on P2), camera-style augmentation | the new items are small: 73 % of missing goggles are under 32 px |
| v3 run 2 | one annotation group per file family of PPE-Unified source C, 3,180 unusable goggles images removed | run 1 learned unlabelled bare heads and hands as background; goggles found on 4 % of source C test images |
| v3 run 2 | 12 epochs over two sessions (`RESUME_FROM`) | run 1 fitted only 6 epochs in Kaggle's time limit |
| v4 | back to v2's 4 classes, sources and anchors; v3's federated loss, fixed labels and camera augmentation | v3 missed more bare heads than v2; ppe102 holds 56 % of its train `no_helmet` boxes, drawn on hair only |
| v4b | v4 with blur, sensor noise and JPEG augmentation off (gamma kept); one factor changed | v4 lost tiny bare heads on UC-PPE; camera augmentation suspected |

### Results on the same test images

Missing items (the alerts), IoU 0.5, each model at its own threshold chosen on val. v1 → v2: 1,566 test images, classes
merged into No-PPE. v2 → v3 / v4: 1,565 common test images, each class counted only where its source labels it.

| Test | v1 | v2 | v3 run 1 | v3 run 2 | v4 | v4b |
|---|---:|---:|---:|---:|---:|---:|
| Missing helmet or vest, recall (v1 → v2 scope) | 0.878 | **0.883** | | | | |
| Missing helmet or vest, precision (v1 → v2 scope) | 0.672 | **0.698** | | | | |
| Missing helmet or vest, recall (v2 → v3 scope) | | 0.883 | **0.897** | 0.889 | 0.890 | 0.886 |
| Missing helmet or vest, precision (v2 → v3 scope) | | 0.765 | 0.730 | 0.765 | **0.791** | **0.823** |
| Bare head (`no_helmet`), recall | | **0.939** | 0.915 | 0.910 | 0.917 | 0.908 |
| Missing vest (`no_vest`), recall | | 0.665 | **0.828** | 0.804 | 0.782 | 0.798 |
| AP50 `no_helmet` / `no_vest` | | **0.909** / 0.616 | 0.883 / **0.714** | 0.888 / 0.696 | 0.903 / 0.700 | 0.901 / 0.711 |
| Test mAP@50, all classes of the model | 0.890 (2 cl.) | 0.824 (4 cl.) | 0.631 (12 cl.) | 0.759 (12 cl.) | **0.870** (4 cl.) | 0.869 (4 cl.) |
| Inference per image, T4 / 4 CPU cores at 800 px | 157 ms / 3.4 s (640 px) | 259 ms / 4.4 s | 232 ms / 4.7 s | 248 ms / 4.6 s | 230 ms / 4.3 s | 250 ms / 4.9 s |

v3 run 2, other missing items (all test images, one threshold per class): boots recall 0.70 / precision 0.85, gloves
0.76 / 0.64, goggles 0.80 / 0.44, mask 0.57 / 0.16.

### The best of each model

| Model | Best at | Weak at |
|---|---|---|
| v1 | fastest (157 ms on T4) | does not say which item is missing |
| **v2** | **bare heads**: 94 % found, 80 missed out of 1,303; best precision on helmet + vest (0.765, tied with v3 run 2) | missing vests: only 2 in 3 found |
| v3 run 1 | most missing helmet + vest found (0.897) | lowest precision (0.730); data errors on 4 items |
| v3 run 2 | **missing vests** (80 % found), worn helmet / vest AP50 (0.943 / 0.932), **boots and gloves** | 37 more bare heads missed than v2; masks and goggles not usable for alerts |
| v4 | **fewest false alarms** (precision 0.791), worn helmet / vest AP50 (0.946 / 0.932), test mAP@50 0.870 | 28 more bare heads missed than v2, 15 of them on the UC-PPE source |
| v4b | **highest precision** on missing items (0.823, 133 fewer false alarms than v2) | 40 more bare heads missed than v2 at its threshold; tiny heads on UC-PPE still lost |

### Decision and next steps

* **v2 stays in production.** Its bare-head recall is the most important figure on a construction site: missing helmets are
  80 % of the missing items in the test set. v3 run 2 matches v2 overall (recall 0.889 against 0.883, same
  precision 0.765), but a 9-box gain out of 1,634 is too small to justify the swap, and it misses more bare heads.
* **v3 run 2** is kept as the six-item demonstrator (boots and gloves usable, masks and goggles off).
* To take the best of both in one model, the next candidate is a **4-class model trained like v3, without the
  ppe102 source** ([Model v4: plan](#model-v4-plan), cause in [Why v3 misses more bare heads](#why-v3-misses-more-bare-heads)): v2's classes and
  `no_helmet` performance, with the federated loss and the corrected labels that gave v3 its `no_vest` gain. Its
  deployment rule is the same: not lower than v2 on recall nor on precision, and no loss on `no_helmet`.
* **Update 2026-12-21: v4 does not pass that rule.** It beats v2 on precision (0.791 against 0.765) and missing vests,
  with the same overall recall, but finds 0.917 of bare heads (v2 0.939, limit 0.929); no threshold chosen on val closes
  the gap. Removing ppe102 recovered part of the loss (108 missed against 117 for v3 run 2, 80 for v2), not all of it.
  See [Model v4: results](#model-v4-results).
* **Update 2026-12-22: v4b does not pass it either** (bare-head recall 0.908). Turning off blur, noise and JPEG did not
  bring back the tiny UC-PPE heads, so the camera augmentation is **not** the main cause. Per the plan set before the
  run, v2 stays in production. See [Model v4b: results](#model-v4b-results).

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

## Model v3: first run

Task P17: 12 classes (helmet, vest, gloves, goggles, boots, mask, each worn or missing), trained with the federated
loss (an image only teaches the classes its source labels).

| | |
|---|---|
| Training | Kaggle notebook `mtrikii/safesiteai-ppe12-training` **version 1** (2026-12-18), Tesla T4, 78 min / epoch: 12 planned epochs did not fit in 10 h, so **6 epochs** with the cosine schedule stretched |
| Data | 29,730 images, 6 sources: train 22,965, val 4,387, test 2,378 |
| Checkpoint | epoch 6, the only one validated (val mAP@50 0.717, mAP@50:95 0.427) |
| Test, 12 classes | mAP@50 **0.631**, mAP@50:95 **0.376** |
| Inference, batch 1 | 232 ms on a T4, 4.7 s on Kaggle's 4 CPU cores |

**Decision: v2 stays in ppe-service.** v3 finds missing vests better but missing helmets worse, after about half of
the epochs v2 had.

### Against v2, helmet and vest

1,565 test images common to both runs. A class is counted only on the images whose source labels it, so the v2 figures
differ from the ones above (Hard Hat Workers never labels vests). Computed by
[`compare_models.py`](../kaggle/ppe/eval/compare_models.py), IoU 0.5.

| Test | v2 | v3 |
|---|---:|---:|
| AP50 helmet / vest | 0.937 / 0.907 | 0.942 / 0.927 |
| **AP50 no_helmet** | **0.909** | 0.883 |
| **AP50 no_vest** | 0.616 | **0.714** |
| *Single threshold* | 0.40 | 0.35 |
| no_helmet recall / precision | **0.939** / 0.785 | 0.915 / 0.781 |
| no_vest recall / precision | 0.665 / **0.669** | **0.828** / 0.568 |
| missing helmet + vest, recall / precision | 0.883 / **0.765** | **0.897** / 0.730 |
| *One threshold per class* | | |
| no_helmet recall / precision | **0.934** / 0.809 | 0.910 / 0.805 |
| no_vest recall / precision | 0.713 / 0.565 | **0.810 / 0.635** |
| missing helmet + vest, recall / precision | 0.889 / 0.756 | 0.890 / **0.767** |

* **One threshold per class**, chosen on val: best F2 for a missing item (recall counts more), best F1 for a worn one.
  With it v3 reaches the deployment rule (recall 0.890 against 0.883 for v2 as deployed, precision 0.767 against
  0.765), but by a margin too small to conclude, and it hides the loss on helmets: 117 missed instead of 80.
* **The merged No-PPE precision of this run's `metrics.json` (0.263) is wrong.** It counted every `no_vest` prediction
  on images where vests are not labelled as a false alarm (3,563 of them). The notebook now leaves them out: 0.731.
  Nobody has checked how many of those predictions are right: look at a sample before using v3 on such scenes.

### The six items

Test, all images, one threshold per class chosen on val (every val image here, so `no_helmet` gets 0.50 and not 0.40
as in the comparison above).

| Missing item | AP50 | Recall | Precision | Boxes |
|---|---:|---:|---:|---:|
| no_helmet | 0.723 | 0.898 | 0.699 | 1,303 |
| no_vest | 0.712 | 0.810 | 0.625 | 331 |
| no_boots | 0.748 | 0.720 | 0.649 | 118 |
| no_gloves | 0.454 | 0.557 | 0.280 | 571 |
| no_mask | 0.384 | 0.583 | 0.133 | 211 |
| no_goggles | 0.279 | 0.632 | 0.213 | 296 |

Worn items, AP50: helmet 0.942, vest 0.924, boots 0.818, gloves 0.725, mask 0.629, goggles 0.237.

**Gloves, goggles and masks are not usable for alerts**: 7 to 9 alerts in 10 are false on the test labels. `goggles`
also drops from 0.581 on val to 0.237 on test. Both come mostly from the data, see below.

### Data errors found after this run

PPE-Unified source C (9,335 images, a third of the data) is itself a merge of single-item sets: the file-name families
`c_PP`, `c_img`, `c_nglov` label gloves only, `c_helmet`, `c_N` heads only, `c_mask-wearing` masks only, `c_packing`,
`c_kp` goggles only. The prep treated it as one group that labels everything, with two effects:

1. **Unlabelled items learned as background**: a bare head in a gloves image taught the model that it is nothing.
   On the test images of source C, 361 of the 427 `no_helmet` false alarms and 558 of the 653 `no_mask` ones are on images
   that do not label the item. Models v1 and v2 never saw these images.
2. **Unusable goggles labels**: `c_packing` and `c_kp` are low-resolution CCTV crops. In the first, worn and missing
   cannot be told apart by eye; the second labels ordinary glasses as goggles. v3 found 4 % of the test goggles of source C,
   against 93 % on Construction-PPE.

Fixed in `prepare_ppe_data.ipynb`: one annotation group per file-name family, a class counts as labelled only if it is
on at least 5 % of the group's images, and `c_packing` / `c_kp` (3,180 images, goggles boxes only) are left out. The
helmet and vest images are the same, so the comparison with v1 and v2 still holds. The gloves, goggles, mask and
12-class figures of run 1 are not comparable with those of the next run.

### Next run

Done: see [Model v3: run 2](#model-v3-run-2).

## Model v3: run 2

Same model and settings as run 1, on the corrected data, with the full 12-epoch schedule.

| | |
|---|---|
| Training | 2 Kaggle sessions, Tesla T4: `mtrikii/safesiteai-ppe12-training` **version 2** (epochs 1–7, 8.9 h), then `mtrikii/safesiteai-ppe12-training-s2` (`RESUME_FROM` its `last.pth`, epochs 8–12, 6.4 h). 15.1 h in all |
| Data | prep v6: 26,550 images, 6 sources: train 20,607, val 3,903, test 2,040. Helmet and vest test boxes identical to v2's |
| Checkpoint | **epoch 10** (val mAP@50 0.789, mAP@50:95 0.466; epoch 12: 0.788 / 0.466, the curve is flat) |
| Test, 12 classes | mAP@50 **0.759**, mAP@50:95 **0.451** (run 1: 0.631 / 0.376, not the same data) |
| Inference, batch 1 | 248 ms on a T4; on Kaggle's 4 CPU cores 4.6 s at 800 px, 3.3 s at 640 px |

**Decision: v2 stays in ppe-service.** v3 meets the deployment rule only with one threshold for all classes, by
0.001 in precision, and still misses more bare heads than v2 (117 against 80), the most frequent violation. It is much
better on missing vests (66 % → 80 % found). The longer schedule and the label fix did not close the `no_helmet` gap.

### Against v2, helmet and vest

Same 1,565 test images and same method as [for run 1](#against-v2-helmet-and-vest).

| Test | v2 | v3 run 2 |
|---|---:|---:|
| AP50 helmet / vest | 0.937 / 0.907 | **0.943 / 0.932** |
| **AP50 no_helmet** | **0.909** | 0.888 |
| **AP50 no_vest** | 0.616 | **0.696** |
| *Single threshold* | 0.40 | 0.45 |
| no_helmet recall / precision | **0.939** / 0.785 | 0.910 / **0.815** |
| no_vest recall / precision | 0.665 / **0.669** | **0.804** / 0.602 |
| missing helmet + vest, recall / precision | 0.883 / 0.765 | **0.889** / 0.765 |
| missed / false alarms | 191 / 444 | **182** / 445 |
| *One threshold per class* | | |
| no_helmet recall / precision | **0.934** / 0.809 | 0.910 / **0.815** |
| no_vest recall / precision | 0.713 / 0.565 | **0.807 / 0.591** |
| missing helmet + vest, recall / precision | 0.889 / 0.756 | 0.889 / **0.762** |

* Single threshold: v3 finds 1,452 missing items against 1,443 for v2, with one false alarm more (precision 0.7654
  against 0.7647). That passes the rule, but the gain is 9 boxes out of 1,634: a different random seed could reverse it.
* The trade between items is clear: +46 missing vests found, −37 bare heads found. On a site where helmets are the main
  rule, that is a step back.
* Session 1 alone (epoch 7) gave precision 0.782 with one threshold per class; the final checkpoint is lower (0.762).
  The val score chose epoch 10 on all 12 classes, not on helmet and vest.

### The six items

Test, all images, one threshold per class chosen on val. Run 1's figures for gloves, goggles and masks are not
comparable (labels fixed in between).

| Missing item | AP50 | Recall | Precision | Boxes | Usable for alerts? |
|---|---:|---:|---:|---:|---|
| no_helmet | 0.861 | 0.902 | 0.805 | 1,303 | yes (v2 better) |
| no_vest | 0.694 | 0.807 | 0.579 | 331 | yes (better than v2) |
| no_boots | 0.768 | 0.695 | 0.845 | 118 | yes, few false alarms, 3 in 10 missed |
| no_gloves | 0.737 | 0.757 | 0.635 | 571 | to verify by the manager |
| no_goggles | 0.714 | 0.802 | 0.444 | 222 | no: 1 alert in 2 is false |
| no_mask | 0.399 | 0.573 | 0.155 | 211 | **no**: 5 alerts in 6 are false |

Worn items, AP50: helmet 0.943, vest 0.930, boots 0.837, gloves 0.733, mask 0.739, goggles 0.750 (run 1: 0.237: the
goggles fix worked).

### Options

1. **Keep v2 only** (current): helmet and vest, best on bare heads, the cheapest on CPU.
2. **v3 for boots and gloves, v2 for helmet and vest**: two models per image, about twice the CPU time (4.4 s + 4.6 s
   per image on 4 cores), so only for snapshots, not live video on CPU.
3. **v3 only**: one model for six items, at the cost of the bare-head recall (0.910 against 0.939). Masks and goggles
   must stay off (`PPE_REQUIRED`) until their data improves.

Chosen on 2026-12-20: option 1, see [Decision and next steps](#decision-and-next-steps).

### Why v3 misses more bare heads

On the 1,565 common test images v3 misses 117 bare heads against 80 for v2, for every cause (not detected 40 / 26,
badly placed 30 / 24, taken for a helmet 26 / 20, score under the threshold 21 / 10) and on every test source
(Construction-PPE 40 / 23, PPE-Unified 31 / 22, Hard Hat Workers 26 / 19, Construction Site Safety 20 / 16).
The cause is in the training data, not in one kind of image:

* **ppe102**, a source added for v3 and used for training only, holds **10,896 of the 19,510 train `no_helmet` boxes
  (56 %**, local copy of the prep data). Its `no_helmet` box covers the **hair only**, a flat strip on top of the head: median height / width
  0.53, against 1.23 in Hard Hat Workers and 1.74 in PPE-Unified, whose box holds the whole head.
* Its images are offices, labs and selfies of people wearing face masks, not construction sites.

v3 thus learned two meanings of "bare head", and the one from ppe102 dominates. This is the most likely cause; only a
training run without ppe102 can confirm it: that is model v4.

## Model v4: plan

Goal: the best of v2 and v3 in one model, v2's bare-head recall with v3's missing-vest recall.

| | v2 | v3 run 2 | **v4** |
|---|---|---|---|
| Classes | 4 | 12 | **4**: helmet, vest, no_helmet, no_vest |
| Sources (train) | hhw, ppeu, ucppe, css | + ppe102, siabar | **hhw, ppeu, ucppe, css** (`EXCLUDE_SOURCES`) |
| PPE-Unified labels | one group for source C | group per file family (fixed) | **fixed**, as v3 |
| Partial labels (federated loss) | no: unlabelled vests learned as background | yes | **yes** |
| Camera augmentation | no | yes | **yes** |
| Anchors | default (32 px on P2) | 16 + 32 px on P2 | **default** (6 % of helmet / vest boxes under 32 px) |
| Epochs | 11 (one session) | 12 (two sessions) | **12, one session** (about 40 min each, ~9,900 train images) |

Same notebook, `train_ppe.ipynb`, on the v3 data (prep v6) cut down by `KEEP_CLASSES` and `EXCLUDE_SOURCES`; kernel
`mtrikii/safesiteai-ppe-v4-training`. Checked locally on a small sample (CPU, 2 epochs): ppe102 and siabar images and
images without a helmet or vest box are dropped, the 4 classes and the default anchors are used.

**Deployment rule** (set before training): v4 replaces v2 only if, on the same 1,565 test images
([`compare_models.py`](../kaggle/ppe/eval/compare_models.py)), its missing helmet + vest recall and precision are both
at least v2's (0.883 / 0.765) **and** its `no_helmet` recall is at least v2's (0.939) minus 0.01.

## Model v4: results

Kaggle kernel `mtrikii/safesiteai-ppe-v4-training` version 1, Tesla T4, 12 epochs in one session (31 min each, 6.5 h of
training), 9,997 train / 2,867 val / 1,565 test images. Local copy of the output: `kaggle-out/train-v8` (without `last.pth`).

| | |
|---|---|
| Checkpoint | epoch **8** (val mAP@50 0.880); validation flat from epoch 8 (0.876–0.880), mAP@50:95 still rising slightly (0.555 → 0.566) |
| Test, 4 classes | mAP@50 **0.870**, mAP@50:95 **0.523** (v2: 0.824 / 0.501) |
| Operating threshold | 0.50, chosen on val (highest threshold keeping val missing-item recall ≥ 0.90) |
| Curves | [training losses](img/ppe/model-v4-loss-curves.png), [validation mAP](img/ppe/model-v4-map-curves.png) |

![Validation mAP per epoch, model v4](img/ppe/model-v4-map-curves.png)

### Against v2 (same 1,565 test images, each class where its source labels it)

| Class, test | v2 (threshold 0.40) | v4 (threshold 0.50) |
|---|---|---|
| helmet | P 0.841 R 0.953, AP50 0.937 | P 0.837 R **0.956**, AP50 **0.946** |
| vest | P 0.854 R 0.898, AP50 0.907 | P 0.857 R **0.920**, AP50 **0.932** |
| `no_helmet` | P 0.785 R **0.939** (80 missed), AP50 **0.909** | P **0.839** R 0.917 (108 missed), AP50 0.903 |
| `no_vest` | P **0.669** R 0.665, AP50 0.616 | P 0.626 R **0.782**, AP50 **0.700** |
| **Missing helmet or vest** | P 0.765 R 0.883 | P **0.791** R **0.890** |

With one threshold per class chosen on val, v4 reaches P 0.763 R 0.896 and `no_helmet` recall 0.920: still below the
rule. Lowering only the `no_helmet` threshold does not help either: at 0.15 its test recall is 0.930 (the limit is
0.929), but missing-item precision falls to 0.686.

**Verdict: v4 does not replace v2** (rule set before training: `no_helmet` recall ≥ 0.929). It is the better model
on every other figure: 3 points more precision on alerts (60 fewer false alarms), 111 → 72 missed vests out of 331.

### Where v4 misses bare heads (test, `no_helmet`, each model at its threshold)

| Source | Boxes | v2 recall (missed) | v4 recall (missed) | v2 / v4 false alarms |
|---|---:|---:|---:|---:|
| Hard Hat Workers (hhw) | 725 | 0.974 (19) | 0.971 (21) | 119 / 103 |
| PPE-Unified (ppeu) | 409 | 0.946 (22) | 0.929 (29) | 129 / 91 |
| UC-PPE (ucppe) | 128 | **0.820 (23)** | **0.703 (38)** | 62 / 19 |
| Construction Site Safety (css) | 41 | 0.610 (16) | 0.512 (20) | 25 / 16 |

The loss is concentrated on UC-PPE (15 of the 28 extra misses). It is not a data difference: v2 and v4 train on the
same UC-PPE images (990), and UC-PPE labels all four classes. It is a **size** effect: 16 of the 17 UC-PPE bare heads
that v2 finds and v4 misses are under 32 px, in large photos (heads of 10–30 px in a 1,600–2,000 px image, so
5–15 px at the 800 px input). Several are detected, with a score up to 0.91, but the box is too far off (IoU < 0.5).

`no_helmet` recall by box size (in original pixels), v2 → v4:

| Source, split | < 16 px | 16–32 px | 32–64 px | ≥ 64 px |
|---|---|---|---|---|
| UC-PPE, test | 0.65 → **0.31** (26 boxes) | 0.70 → 0.57 (37) | 0.83 → 0.75 (12) | 0.98 → 0.98 (53) |
| UC-PPE, val | 0.28 → **0.00** (29) | 0.56 → 0.41 (32) | 0.92 → 0.77 (13) | 0.93 → 0.91 (54) |
| css, test | 0.23 → 0.08 (13) | 0.50 → 0.50 (6) | 0.83 → 0.67 (6) | 0.88 → 0.81 (16) |
| Hard Hat Workers, test | 0.94 → 0.94 (17) | 0.97 → 0.96 (337) | 0.98 → 0.98 (327) | 0.98 → 0.98 (44) |

Hard Hat Workers images are small (416 px) and enlarged to 800 px, so their small heads are not tiny for the model:
both models are equal there. The loss appears only where heads are a few pixels wide at the model input.

**Most likely cause: the camera augmentation** (`CAMERA_AUG`: blur, sensor noise, JPEG quality 30–80), new in v4
compared with v2. It erases the few pixels of a tiny head while keeping its box as a target, which teaches the model
that such blurred spots can be bare heads or background alike. v4 also changed two other things (federated loss,
fixed PPE-Unified labels), which act on PPE-Unified, not on UC-PPE: they are less likely causes. Only a run with
`CAMERA_AUG` off, all else equal, can confirm it (about 6.5 h of T4).

v3 supports this: it had the same weakness on UC-PPE (40 bare heads missed against 23 for v2, see
[Why v3 misses more bare heads](#why-v3-misses-more-bare-heads)), and removing ppe102 barely changed it (38 for v4),
while it helped on Hard Hat Workers (26 → 21). Camera augmentation is the only change v3 and v4 share that v2 lacks.

## Model v4b: results

Kaggle kernel `mtrikii/safesiteai-ppe-v4b-training` version 1, Tesla T4, 12 epochs in one session (34 min each, 6.8 h of
training), same data, split and settings as v4 except `CAMERA_AUG`: blur, motion blur, sensor noise and JPEG off, gamma
kept. Local copy of the output: `kaggle-out/train-v9` (without `last.pth`).

| | |
|---|---|
| Checkpoint | epoch **10** (val mAP@50 0.887; v4: epoch 8, 0.880) |
| Test, 4 classes | mAP@50 **0.869**, mAP@50:95 0.520 (v4: 0.870 / 0.523, v2: 0.824 / 0.501) |
| Operating threshold | **0.70**, chosen on val by the same rule as v2 and v4 (highest threshold keeping val missing-item recall ≥ 0.90) |
| Curves | [training losses](img/ppe/model-v4b-loss-curves.png), [validation mAP](img/ppe/model-v4b-map-curves.png) |

![Validation mAP per epoch, model v4b](img/ppe/model-v4b-map-curves.png)

### Against v2 and v4 (same 1,565 test images, each model at its own threshold)

| Class, test | v2 (0.40) | v4 (0.50) | v4b (0.70) |
|---|---|---|---|
| helmet | P 0.841 R 0.953 | P 0.837 R **0.956** | P **0.877** R 0.938 |
| vest | P 0.854 R 0.898 | P 0.857 R **0.920** | P **0.903** R 0.905 |
| `no_helmet` | P 0.785 R **0.939** (80 missed) | P 0.839 R 0.917 (108 missed) | P **0.862** R 0.908 (120 missed) |
| `no_vest` | P 0.669 R 0.665 | P 0.626 R 0.782 | P **0.684** R **0.798** |
| **Missing helmet or vest** | P 0.765 R 0.883 | P 0.791 R **0.890** | P **0.823** R 0.886 |

**Deployment rule** (set before training, same as v4): missing-item recall ≥ 0.883 (0.886, yes), precision ≥ 0.765
(0.823, yes), `no_helmet` recall ≥ 0.929 (**0.908, no**). **Verdict: v4b does not replace v2.**

**Other thresholds.** v4b's threshold (0.70) is higher than v2's (0.40). On val, at 0.45, v4b equals v2 on precision
(0.766) and on bare heads (0.939 against 0.938), and finds more missing items (0.919 against 0.900). On test, at
that same 0.45, it still loses on bare heads: 0.922 (101 missed), precision 0.760. On test, no single threshold
meets the bare-head and precision limits together: at 0.35, bare-head recall reaches 0.929, but precision falls to
0.730. The rule is applied at the threshold chosen on val: picking one on test would be tuning on the test set.

### Was the camera augmentation the cause? No

`no_helmet` recall on the sources where v4 lost bare heads, test, each model at its own threshold (missed boxes):

| Source | Boxes | v2 | v4 | v4b | v4b at 0.45 |
|---|---:|---:|---:|---:|---:|
| UC-PPE | 128 | **0.820 (23)** | 0.703 (38) | 0.680 (41) | 0.750 (32) |
| UC-PPE, heads < 16 px | 26 | **0.65** | 0.31 | 0.23 | 0.46 |
| PPE-Unified | 409 | **0.946 (22)** | 0.929 (29) | 0.919 (33) | 0.936 (26) |
| Hard Hat Workers | 725 | **0.974 (19)** | 0.971 (21) | 0.964 (26) | 0.968 (23) |
| Construction Site Safety | 41 | **0.610 (16)** | 0.512 (20) | 0.512 (20) | 0.512 (20) |

On validation, UC-PPE heads under 16 px: v2 0.28, v4 0.00, v4b 0.00 (29 boxes).

The tiny UC-PPE heads are still lost: removing blur, noise and JPEG brought back none of them at the operating
threshold, and part of them only at a lower one. The hypothesis of [Model v4: results](#model-v4-results) is
**rejected**: camera augmentation is not the main cause. What v4b still has and v2 lacks:

| Remaining difference with v2 | Possible effect on tiny bare heads |
|---|---|
| federated loss | changes how each image teaches background; UC-PPE labels all four classes, so the direct effect there should be small |
| v3 data (prep v6): fixed PPE-Unified labels, filtered sources | more `no_helmet` boxes from PPE-Unified, of a different size profile |
| gamma augmentation (kept) | changes brightness only, unlikely to erase a head |

**Where v4b is better**: the fewest false alarms of all models (311 against 444 for v2, 384 for v4) and missing
vests (0.798 against 0.665 for v2), at the same overall recall.

**Decision (2026-12-22): v2 stays in production**, as planned before the run. Each new test of one factor costs
about 7 h of T4. The tiny bare heads are better addressed by field images from the console (P15 export, #29) and
by inference on image tiles than by another full training run now.
