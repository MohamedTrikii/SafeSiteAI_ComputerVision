"""PPE-to-person association and compliance status. Pure Python: no torch, testable without weights.

Rule
----
1. Detections under their class threshold are ignored.
2. Each remaining detection goes to the person box that covers the largest share of it
   (IoA = intersection / detection area), if that share is at least ``min_ioa``.
   Ties: the person whose box contains the detection centre, then the smaller person box (the closer person when
   two overlap). A detection that matches no person is dropped (counted in ``unassigned``).
3. Status per person (a missed No-PPE is worse than a false alarm, so No-PPE wins).

   Models v2 (4 classes: helmet, vest) and v3 (12 classes: helmet, vest, gloves, goggles, boots, mask) tell which
   item each box is about (``item``), so the required items count (``AssociationConfig.required``, default helmet
   and vest):
   * a missing required item (e.g. no_helmet, no_vest) -> ``non_compliant``
   * every required item seen worn                     -> ``compliant``
   * otherwise (e.g. helmet seen, vest not visible)    -> ``to_verify``

   Model v1 (2 classes, ``item`` is None) cannot tell a helmet from a vest:
   * any No-PPE  -> ``non_compliant``
   * else any PPE -> ``compliant``
   * else         -> ``to_verify`` (nothing conclusive: hidden head, too small, too far...)

The API labels stay ``PPE`` / ``No-PPE`` for both models (contract unchanged).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Mapping

Label = Literal["PPE", "No-PPE"]
Status = Literal["compliant", "non_compliant", "to_verify"]
Item = Literal["helmet", "vest", "gloves", "goggles", "boots", "mask"]
ITEMS: tuple[str, ...] = ("helmet", "vest", "gloves", "goggles", "boots", "mask")
DEFAULT_REQUIRED: tuple[str, ...] = ("helmet", "vest")


@dataclass(frozen=True)
class Detection:
    label: Label
    box: tuple[float, float, float, float]   # xmin, ymin, xmax, ymax in pixels
    score: float
    item: Item | None = None                 # models v2 / v3 only: which PPE item the box is about


@dataclass(frozen=True)
class AssociationConfig:
    ppe_threshold: float = 0.30
    no_ppe_threshold: float = 0.30
    min_ioa: float = 0.5
    required: tuple[str, ...] = DEFAULT_REQUIRED   # items a person must wear (models v2 / v3 only)
    # (label, item) -> threshold, for checkpoints with one threshold per class; the others use the two above
    item_thresholds: Mapping[tuple[str, str | None], float] = field(default_factory=dict)

    def threshold(self, label: str, item: str | None = None) -> float:
        default = self.no_ppe_threshold if label == "No-PPE" else self.ppe_threshold
        return self.item_thresholds.get((label, item), default)

    @property
    def min_threshold(self) -> float:
        return min(self.ppe_threshold, self.no_ppe_threshold, *self.item_thresholds.values())


@dataclass
class PersonResult:
    person_id: int
    status: Status
    detections: list[Detection] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)    # required items detected as missing
    not_seen: list[str] = field(default_factory=list)   # required items with no detection (worn or missing)


def _area(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def ioa(det_box, person_box) -> float:
    """Share of the detection box inside the person box, in [0, 1]."""
    ix = max(0.0, min(det_box[2], person_box[2]) - max(det_box[0], person_box[0]))
    iy = max(0.0, min(det_box[3], person_box[3]) - max(det_box[1], person_box[1]))
    a = _area(det_box)
    return (ix * iy) / a if a > 0 else 0.0


def _contains_centre(person_box, det_box) -> bool:
    cx, cy = (det_box[0] + det_box[2]) / 2, (det_box[1] + det_box[3]) / 2
    return person_box[0] <= cx <= person_box[2] and person_box[1] <= cy <= person_box[3]


def assign(det: Detection, persons: list[tuple[int, tuple[float, float, float, float]]], min_ioa: float) -> int | None:
    """Id of the person a detection belongs to, or None."""
    best_key, best_id = None, None
    for pid, pbox in persons:
        share = ioa(det.box, pbox)
        if share < min_ioa:
            continue
        key = (round(share, 6), _contains_centre(pbox, det.box), -_area(pbox))
        if best_key is None or key > best_key:
            best_key, best_id = key, pid
    return best_id


def status_of(dets: list[Detection], required: tuple[str, ...] = DEFAULT_REQUIRED) -> Status:
    if any(d.item is not None for d in dets):
        if any(d.label == "No-PPE" and d.item in required for d in dets):
            return "non_compliant"
        worn = {d.item for d in dets if d.label == "PPE"}
        return "compliant" if required and all(i in worn for i in required) else "to_verify"
    if any(d.label == "No-PPE" for d in dets):
        return "non_compliant"
    if any(d.label == "PPE" for d in dets):
        return "compliant"
    return "to_verify"


def required_report(dets: list[Detection], required: tuple[str, ...] = DEFAULT_REQUIRED) -> tuple[list[str], list[str]]:
    """(missing, not_seen): required items with a No-PPE box, and required items with no box at all, in ``required``
    order. Both empty for the boxes of a 2-class model, which do not say which item they are about (ppe-service also
    empties them when the loaded model has no items, for a person without any box)."""
    if any(d.item is None for d in dets):
        return [], []
    missing = [i for i in required if any(d.label == "No-PPE" and d.item == i for d in dets)]
    seen = {d.item for d in dets}
    return missing, [i for i in required if i not in seen]


def associate(detections: list[Detection], persons: list[tuple[int, tuple[float, float, float, float]]],
              cfg: AssociationConfig = AssociationConfig()) -> tuple[list[PersonResult], int]:
    """Returns one result per person (input order) and the number of kept detections assigned to nobody."""
    per_person: dict[int, list[Detection]] = {pid: [] for pid, _ in persons}
    unassigned = 0
    for d in sorted(detections, key=lambda d: -d.score):
        if d.score < cfg.threshold(d.label, d.item):
            continue
        pid = assign(d, persons, cfg.min_ioa)
        if pid is None:
            unassigned += 1
        else:
            per_person[pid].append(d)
    results = [PersonResult(pid, status_of(per_person[pid], cfg.required), per_person[pid],
                            *required_report(per_person[pid], cfg.required))
               for pid, _ in persons]
    return results, unassigned
