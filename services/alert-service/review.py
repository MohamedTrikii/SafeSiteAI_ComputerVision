"""Reviewed alerts as training data (P15, #29): CRISP-DM phase 6 back to phases 2 and 3.

When a missing-PPE alert is raised, the service keeps a training image next to the evidence:

* ``review.jpg``: the whole frame, grey except the person's box with a 25 % margin, faces pixelated before the
  file is written. The frame keeps its size so that the training (shorter side resized to 800 px) sees the heads at
  their real scale: a close-up alone would be enlarged about 9 times. The grey also hides the other persons of the
  frame, whom nobody reviewed;
* ``review.json``: the visible area, the person's box and the model's PPE boxes for that person, in frame pixels.

The HSE manager's decision then gives the label of the boxes the alert was about:

==========================================  ============================================================
Decision                                    Exported labels
==========================================  ============================================================
true_violation                              the model's No-PPE box of each missing item -> ``no_<item>``
false_alarm, reason ``ppe_worn``            the same boxes -> ``<item>`` (hard negative: the model's error)
false_alarm, other reasons                  not exported (no box can be labelled), listed in the manifest
==========================================  ============================================================

Only the reviewed items are labelled: the other boxes of the visible area are the model's and nobody checked them.
The file name starts with the labelled items (``helmet+vest__al-...jpg``): the prep notebook uses it as the
annotation group, so the other classes are not counted as background on these images.

Faces: every face box of face-id-service is pixelated, then for each head box of the person (helmet / no_helmet)
the face zone (lower 55 % of the box and half a box below), and the top 18 % of the box of every person whose head
was not detected. Mask and goggles are worn on the face: their alerts are not exported.
"""

from __future__ import annotations

import io
import json
import math
import zipfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from shared.schemas import Alert, AnalyzeResponse

MARGIN = 0.25
GREY = (114, 114, 114)                      # outside the reviewed person (as a letterbox)
HEAD_ITEMS = {"helmet"}
FACE_ITEMS = {"mask", "goggles"}            # labels on the face: blurring would erase them
# Same ids as the 12-class scheme of kaggle/ppe/prepare_ppe_data.ipynb (its class_map matches names anyway).
CATEGORIES = ["helmet", "vest", "no_helmet", "no_vest", "gloves", "no_gloves", "goggles", "no_goggles",
              "boots", "no_boots", "mask", "no_mask"]
CAT_ID = {name: i + 1 for i, name in enumerate(CATEGORIES)}


def _clip(box, w: float, h: float) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = box
    return max(0.0, x0), max(0.0, y0), min(float(w), x1), min(float(h), y1)


def _round(box) -> list[float]:
    return [round(float(v), 1) for v in box]


def pixelate(img: Image.Image, box) -> None:
    """Replace the box by about 6 blocks across its longer side (in place)."""
    x0, y0, x1, y1 = (round(v) for v in _clip(box, img.width, img.height))
    w, h = x1 - x0, y1 - y0
    if w < 1 or h < 1:
        return
    block = max(2, math.ceil(max(w, h) / 6))
    region = img.crop((x0, y0, x1, y1))
    small = region.resize((max(1, w // block), max(1, h // block)), Image.BILINEAR)
    img.paste(small.resize((w, h), Image.NEAREST), (x0, y0))


def face_zones(person_box, head_boxes: list, other_persons: list, faces: list) -> list[tuple[float, ...]]:
    """Regions to pixelate, in frame pixels (see the module docstring)."""
    zones = [tuple(f) for f in faces]
    for x0, y0, x1, y1 in head_boxes:
        h = y1 - y0
        zones.append((x0, y0 + 0.45 * h, x1, y1 + 0.5 * h))
    for x0, y0, x1, y1 in ([] if head_boxes else [person_box]) + list(other_persons):
        zones.append((x0, y0, x1, y0 + 0.18 * (y1 - y0)))
    return zones


def save_review(image: Image.Image, folder: Path, analysis: AnalyzeResponse, person_id: int) -> bool:
    """Write review.jpg and review.json for this person; False when the person is not in the analysis."""
    person = next((p for p in analysis.persons if p.id == person_id), None)
    if person is None:
        return False
    img = image.convert("RGB")
    x0, y0, x1, y1 = person.box
    mx, my = (x1 - x0) * MARGIN, (y1 - y0) * MARGIN
    cut = tuple(round(v) for v in _clip((x0 - mx, y0 - my, x1 + mx, y1 + my), img.width, img.height))
    res = next((r for r in analysis.ppe if r.person_id == person_id), None)
    detections = list(res.detections) if res else []
    heads = [d.box for d in detections if d.item in HEAD_ITEMS]
    others = [p.box for p in analysis.persons if p.id != person_id]
    faces = [i.face_box for i in analysis.identities if i.face_box is not None]
    for zone in face_zones(person.box, heads, others, faces):
        pixelate(img, zone)
    folder.mkdir(parents=True, exist_ok=True)
    out = Image.new("RGB", img.size, GREY)
    out.paste(img.crop(cut), cut[:2])
    out.save(folder / "review.jpg", quality=92)
    meta = {"visible": list(cut), "size": [img.width, img.height], "person_box": _round(person.box),
            "detections": [{"label": d.label, "item": d.item, "score": round(d.score, 3), "box": _round(d.box)}
                           for d in detections]}
    (folder / "review.json").write_text(json.dumps(meta))
    return True


@dataclass
class Labelled:
    items: list[str]
    boxes: list[tuple[str, list[float]]]       # (category, [xmin, ymin, xmax, ymax]) in frame pixels


def labels(alert: Alert, review: dict | None) -> Labelled | str:
    """The labelled boxes of a reviewed alert, or why it cannot be exported."""
    d = alert.decision
    if d is None:
        return "not reviewed"
    if alert.kind != "missing_ppe":
        return f"{alert.kind} alert: no PPE box"
    if d.verdict == "true_violation":
        worn = False
    elif d.reason == "ppe_worn":
        worn = True
    else:
        return f"false alarm ({d.reason}): no box can be labelled"
    if review is None:
        return "no training image (alert raised before P15, or deleted after the retention period)"
    items, boxes = [], []
    for item in (i for i in alert.missing if i not in FACE_ITEMS):
        found = _missing_boxes(review, item)
        if found:
            items.append(item)
            boxes += [(item if worn else f"no_{item}", b) for b in found]
    if boxes:
        return Labelled(items, boxes)
    if all(i in FACE_ITEMS for i in alert.missing):
        return f"{', '.join(alert.missing)} worn on the face: not exported (privacy)"
    return f"no box of the model for {', '.join(alert.missing)}"


def _missing_boxes(review: dict, item: str) -> list[list[float]]:
    """The model's No-PPE boxes of this item, clipped to the visible area, at least 2 px wide and high."""
    vx0, vy0, vx1, vy1 = review["visible"]
    out = []
    for det in review["detections"]:
        if det["item"] == item and det["label"] == "No-PPE":
            x0, y0, x1, y1 = det["box"]
            box = _round((max(x0, vx0), max(y0, vy0), min(x1, vx1), min(y1, vy1)))
            if box[2] - box[0] >= 2 and box[3] - box[1] >= 2:
                out.append(box)
    return out


def export(alerts: list[Alert], evidence_dir: Path) -> tuple[bytes, dict]:
    """Zip in the layout the prep notebook reads (Roboflow COCO export): train/_annotations.coco.json + images."""
    coco = {"info": {"description": "SafeSiteAI field reviews (alert-service export)", "version": "1.0"},
            "categories": [{"id": i, "name": n} for n, i in CAT_ID.items()], "images": [], "annotations": []}
    manifest = []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for a in sorted(alerts, key=lambda x: x.confirmed_at):
            folder = evidence_dir / a.id
            meta_path, jpg = folder / "review.json", folder / "review.jpg"
            review = json.loads(meta_path.read_text()) if meta_path.is_file() and jpg.is_file() else None
            got = labels(a, review)
            entry = {"alert_id": a.id, "camera_id": a.camera_id, "confirmed_at": a.confirmed_at.isoformat(),
                     "missing": a.missing, "verdict": a.decision.verdict if a.decision else None,
                     "reason": a.decision.reason if a.decision else None}
            if isinstance(got, str):
                manifest.append({**entry, "exported": False, "why": got})
                continue
            image_id = len(coco["images"]) + 1
            name = f"{'+'.join(got.items)}__{a.id}.jpg"
            z.write(jpg, f"train/{name}")
            coco["images"].append({"id": image_id, "file_name": name, "width": review["size"][0],
                                   "height": review["size"][1], **entry})
            for cat, (x0, y0, x1, y1) in got.boxes:
                coco["annotations"].append({"id": len(coco["annotations"]) + 1, "image_id": image_id,
                                            "category_id": CAT_ID[cat], "bbox": [x0, y0, x1 - x0, y1 - y0],
                                            "area": round((x1 - x0) * (y1 - y0), 1), "iscrowd": 0})
            manifest.append({**entry, "exported": True, "file": f"train/{name}",
                             "labels": sorted({c for c, _ in got.boxes})})
        z.writestr("train/_annotations.coco.json", json.dumps(coco))
        summary = {"alerts": len(manifest), "images": len(coco["images"]), "boxes": len(coco["annotations"]),
                   "by_label": {n: sum(1 for x in coco["annotations"] if x["category_id"] == i)
                                for n, i in CAT_ID.items() if any(x["category_id"] == i for x in coco["annotations"])}}
        z.writestr("manifest.json", json.dumps({"summary": summary, "alerts": manifest}, indent=1))
    return buf.getvalue(), summary
