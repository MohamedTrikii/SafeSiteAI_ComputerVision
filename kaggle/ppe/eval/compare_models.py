"""Compare two PPE models (v2 against v3 or v4) on the same images, from the ``predictions.pt`` of their training runs.

The sources do not label the same items (Hard Hat Workers never labels vests), so each class is counted only on the
images whose source labels it. That list (``annotated``) comes from the second run (v3 or v4) and is applied to both models.
Images are paired by source and helmet / vest boxes; the second run's images without such a box are left out.

Each model is measured at its single checkpoint threshold, then at one threshold per class, chosen on val only:
the best F2 for a missing item (recall counts more: a miss is a missed alert), the best F1 for a worn one.

    py kaggle/ppe/eval/compare_models.py ../kaggle-out/train-v4 ../kaggle-out/train-v5

CPU only, about one minute. The second folder must be a run of the v3 data (12 classes, or 4 for v4).

At the end: missing-item recall per source and per box size (where a model loses), and the deployment rule
(the second model replaces the first only if its missing helmet + vest recall and precision are both at least the
first's, and its no_helmet recall at least the first's minus ``--helmet-margin``), each model at its single threshold.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from torchvision.ops import box_iou

SHARED = ("helmet", "vest", "no_helmet", "no_vest")     # same label ids (1-4) in the 4-class and 12-class schemes
GRID = [round(0.05 * i, 2) for i in range(1, 20)]


def load(folder):
    p = torch.load(Path(folder) / "predictions.pt", map_location="cpu", weights_only=True)
    assert tuple(p["classes"][1:5]) == SHARED, p["classes"]
    return p


def pair_images(a, b):
    """[(index in a, index in b)] of the images both runs hold."""
    def index(split):
        d = defaultdict(list)
        for i, (g, s) in enumerate(zip(split["gts"], split["sources"])):
            boxes = sorted((int(l), *(round(float(c), 1) for c in x))
                           for x, l in zip(g["boxes"], g["labels"]) if l <= 4)
            if boxes:
                d[s, tuple(boxes)].append(i)
        return d
    ia, ib = index(a), index(b)
    return [(v[0], ib[k][0]) for k, v in ia.items() if len(v) == 1 and len(ib.get(k, ())) == 1]


def scored(preds, gts, cid, idx, iou_thr=0.5):
    """(scores, is true positive, number of boxes) of a class; idx = [(prediction index, ground truth index)]."""
    scores, hits, n = [], [], 0
    for i, j in idx:
        p, g = preds[i], gts[j]
        if not bool(g["annotated"][cid]):
            continue
        gb = g["boxes"][g["labels"] == cid]
        n += len(gb)
        m = p["labels"] == cid
        order = p["scores"][m].argsort(descending=True)
        pb, s = p["boxes"][m][order], p["scores"][m][order]
        free = torch.ones(len(gb), dtype=torch.bool)
        ious = box_iou(pb, gb)
        for k in range(len(pb)):
            row = torch.where(free, ious[k], -1.0) if len(gb) else None
            hit = row is not None and float(row.max()) >= iou_thr
            if hit:
                free[int(row.argmax())] = False
            scores.append(float(s[k]))
            hits.append(hit)
    scores, hits = np.array(scores), np.array(hits, dtype=bool)
    order = np.argsort(-scores, kind="stable")
    return scores[order], hits[order], n


def at(sc, thr):
    scores, hits, n = sc
    kept = scores >= thr
    tp = int(hits[kept].sum())
    fp = int(kept.sum()) - tp
    return {"thr": thr, "precision": tp / max(tp + fp, 1), "recall": tp / max(n, 1), "tp": tp, "fp": fp, "fn": n - tp}


def ap50(sc):
    _, hits, n = sc
    if not n or not len(hits):
        return 0.0
    r, p = hits.cumsum() / n, hits.cumsum() / np.arange(1, len(hits) + 1)
    p = np.maximum.accumulate(p[::-1])[::-1]
    return float(np.mean([p[np.searchsorted(r, t)] if t <= r[-1] else 0.0 for t in np.linspace(0, 1, 101)]))


def best_threshold(sc, beta):
    def f(t):
        m = at(sc, t)
        d = beta**2 * m["precision"] + m["recall"]
        return (1 + beta**2) * m["precision"] * m["recall"] / d if d else 0.0
    return max(GRID, key=lambda t: (f(t), t))


def missing_total(rows):
    tp, fp, fn = (sum(r[k] for c, r in rows.items() if c.startswith("no_")) for k in ("tp", "fp", "fn"))
    return {"precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1), "tp": tp, "fp": fp, "fn": fn}


SIZE_BINS = ((0, 16, "<16"), (16, 32, "16-32"), (32, 64, "32-64"), (64, 1e9, ">=64"))


def gt_hits(preds, gts, cid, idx, thr, iou_thr=0.5):
    """[(source index j, box size in original px, found)] for each ground-truth box of class cid, one-to-one matching
    by decreasing score among the predictions kept at thr (same rule as scored)."""
    out = []
    for i, j in idx:
        p, g = preds[i], gts[j]
        if not bool(g["annotated"][cid]):
            continue
        gb = g["boxes"][g["labels"] == cid]
        if not len(gb):
            continue
        m = (p["labels"] == cid) & (p["scores"] >= thr)
        pb = p["boxes"][m][p["scores"][m].argsort(descending=True)]
        free = torch.ones(len(gb), dtype=torch.bool)
        ious = box_iou(pb, gb)
        for k in range(len(pb)):
            row = torch.where(free, ious[k], -1.0)
            if float(row.max()) >= iou_thr:
                free[int(row.argmax())] = False
        sizes = ((gb[:, 2] - gb[:, 0]) * (gb[:, 3] - gb[:, 1])).clamp(min=0).sqrt()
        out += [(j, float(s), not bool(f)) for s, f in zip(sizes, free)]
    return out


def breakdown(a, b, pairs, thr_a, thr_b, split):
    """Recall of each missing item per source and per size bin, first -> second model."""
    res = {}
    for cid, c in ((3, "no_helmet"), (4, "no_vest")):
        ha = gt_hits(a[split]["preds"], b[split]["gts"], cid, pairs, thr_a)
        hb = gt_hits(b[split]["preds"], b[split]["gts"], cid, [(j, j) for _, j in pairs], thr_b)
        src = b[split]["sources"]
        print(f"\n{c} recall, first -> second ({split}, single thresholds {thr_a:.2f} / {thr_b:.2f})")
        res[c] = {}
        for s in sorted({src[j] for j, _, _ in hb}):
            cells = []
            for lo, hi, name in SIZE_BINS:
                fa = [f for j, z, f in ha if src[j] == s and lo <= z < hi]
                fb = [f for j, z, f in hb if src[j] == s and lo <= z < hi]
                if fb:
                    cells.append(f"{name} {np.mean(fa):.2f}->{np.mean(fb):.2f} ({len(fb)})")
                    res[c].setdefault(s, {})[name] = {"n": len(fb), "first": float(np.mean(fa)), "second": float(np.mean(fb))}
            ma = sum(not f for j, _, f in ha if src[j] == s); mb = sum(not f for j, _, f in hb if src[j] == s)
            print(f"    {s:6s} missed {ma:3d} -> {mb:3d} | " + " | ".join(cells))
    return res


def rule(out, margin):
    f, s = out["first"]["single"], out["second"]["single"]
    checks = {
        "missing recall": (s["test_missing"]["recall"], f["test_missing"]["recall"]),
        "missing precision": (s["test_missing"]["precision"], f["test_missing"]["precision"]),
        "no_helmet recall": (s["test"]["no_helmet"]["recall"], f["test"]["no_helmet"]["recall"] - margin),
    }
    print("\ndeployment rule (test, single thresholds): second replaces first if")
    ok = True
    for name, (v, need) in checks.items():
        good = v >= need - 1e-9
        ok &= good
        print(f"    {name:18s} {v:.3f} >= {need:.3f}  {'yes' if good else 'NO'}")
    print(f"    -> {'PASSES: the second model can replace the first' if ok else 'FAILS: keep the first model'}")
    return {"passes": ok, "checks": {k: {"value": v, "needed": n} for k, (v, n) in checks.items()}}


def show(name, m):
    print(f"    {name:10s} thr {m['thr']:.2f} | P {m['precision']:.3f} R {m['recall']:.3f} | "
          f"tp {m['tp']} fp {m['fp']} fn {m['fn']}" + (f" | AP50 {m['ap50']:.3f}" if "ap50" in m else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("first")
    ap.add_argument("second", help="run on the v3 data (v3 or v4): its gts carry `annotated`")
    ap.add_argument("--json", help="write the results to this file")
    ap.add_argument("--helmet-margin", type=float, default=0.01,
                    help="no_helmet recall the second model may lose against the first (default 0.01)")
    args = ap.parse_args()
    a, b = load(args.first), load(args.second)
    pairs = {s: pair_images(a[s], b[s]) for s in ("val", "test")}
    print({s: f"{len(p)} common images of {len(a[s]['gts'])} / {len(b[s]['gts'])}" for s, p in pairs.items()})
    out = {}

    def report(name, run, idx, classes):
        val = {c: scored(run["val"]["preds"], b["val"]["gts"], i, idx["val"]) for i, c in classes}
        test = {c: scored(run["test"]["preds"], b["test"]["gts"], i, idx["test"]) for i, c in classes}
        thr = {c: best_threshold(val[c], 2 if c.startswith("no_") else 1) for _, c in classes}
        out[name] = {"thresholds": thr}
        for rule, t in (("single", {c: run["score_threshold"] for c in thr}), ("per_class", thr)):
            rows = {c: {**at(test[c], t[c]), "ap50": ap50(test[c])} for c in thr}
            total = missing_total(rows)
            vtotal = missing_total({c: at(val[c], t[c]) for c in thr})
            out[name][rule] = {"test": rows, "test_missing": total, "val_missing": vtotal}
            print(f"\n{name}, {rule} threshold (test)")
            for c, m in rows.items():
                show(c, m)
            print(f"    missing items: test P {total['precision']:.3f} R {total['recall']:.3f} "
                  f"(fp {total['fp']} fn {total['fn']}) | val P {vtotal['precision']:.3f} R {vtotal['recall']:.3f}")

    shared = list(enumerate(SHARED, start=1))
    report("first", a, pairs, shared)
    report("second", b, {s: [(j, j) for _, j in p] for s, p in pairs.items()}, shared)
    report("second, all classes and images", b, {s: [(j, j) for j in range(len(b[s]["gts"]))] for s in pairs},
           list(enumerate(b["classes"][1:], start=1)))
    for split in ("test", "val"):
        out[f"breakdown_{split}"] = breakdown(a, b, pairs[split], a["score_threshold"], b["score_threshold"], split)
    out["rule"] = rule(out, args.helmet_margin)
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
