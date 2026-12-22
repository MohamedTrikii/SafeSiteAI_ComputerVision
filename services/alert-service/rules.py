"""Zone rules applied to one analysis: which rule each frame violates (pure functions, no I/O).

A person is inside a zone when their foot point (bottom-center of the box) is inside the polygon, as in the
orchestrator. One frame can give several violations: one per person and rule (missing PPE, forbidden zone, vehicle
too close) and one per zone (capacity).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from shared.schemas import ActiveHours, AnalyzeResponse, Person, ZoneRule, foot_point

# Alert details are read by the HSE managers (console, Telegram, e-mail, annotated photo): in French.
ITEM_FR = {"helmet": "casque", "vest": "gilet", "gloves": "gants", "goggles": "lunettes", "boots": "bottes",
           "mask": "masque"}
SEVERITY = {"forbidden_zone": "danger", "vehicle_proximity": "danger", "missing_ppe": "warning", "capacity": "warning"}


@dataclass(frozen=True)
class Violation:
    rule_id: str
    kind: str                       # AlertKind
    subject: str                    # who: "track:7", "person:2" (no tracking) or "zone" (capacity)
    detail: str
    missing: tuple[str, ...] = ()
    box: tuple[float, ...] | None = None    # the person's box, for the close-up
    track_id: int | None = None
    person_id: int | None = None            # id in this analysis: which PPE result the alert is about

    @property
    def severity(self) -> str:
        return SEVERITY[self.kind]

    @property
    def key(self) -> tuple[str, str, str]:
        """What k-of-n confirmation and cooldown follow: same rule, same kind, same person."""
        return (self.rule_id, self.kind, self.subject)


def inside(point: tuple[float, float], polygon: list[list[float]]) -> bool:
    """Ray casting; a point on an edge counts as inside."""
    x, y = point
    hit = False
    n = len(polygon)
    for i in range(n):
        (x1, y1), (x2, y2) = polygon[i], polygon[(i + 1) % n]
        if min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2):
            cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
            if abs(cross) < 1e-9:
                return True
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def is_active(hours: ActiveHours | None, at: datetime, tz: ZoneInfo) -> bool:
    if hours is None:
        return True
    local = at.astimezone(tz)
    t, day = local.time(), local.weekday()
    if hours.start < hours.end:
        return day in hours.days and hours.start <= t < hours.end
    # spans midnight: the part after midnight belongs to the previous day's window
    if t >= hours.start:
        return day in hours.days
    return t < hours.end and (day - 1) % 7 in hours.days


def _fr(number: str) -> str:
    """French decimal comma: 1.5 -> 1,5."""
    return number.replace(".", ",")


def subject(p: Person) -> str:
    return f"track:{p.track_id}" if p.track_id is not None else f"person:{p.id}"


def violations(rules: list[ZoneRule], analysis: AnalyzeResponse, at: datetime, tz: ZoneInfo) -> list[Violation]:
    ppe = {r.person_id: r for r in analysis.ppe}
    out: list[Violation] = []
    for rule in rules:
        if not rule.enabled or not is_active(rule.active_hours, at, tz):
            continue
        people = [p for p in analysis.persons if inside(foot_point(p.box), rule.polygon)]
        for p in people:
            base = dict(rule_id=rule.id, subject=subject(p), box=tuple(p.box), track_id=p.track_id, person_id=p.id)
            if rule.forbidden:
                out.append(Violation(kind="forbidden_zone", detail=f"personne en zone interdite · zone {rule.name}", **base))
            res = ppe.get(p.id)
            missing = tuple(i for i in rule.required_ppe if res is not None and i in res.missing)
            if missing:
                out.append(Violation(kind="missing_ppe", missing=missing,
                                     detail=f"EPI manquant : {', '.join(ITEM_FR.get(i, i) for i in missing)} · "
                                            f"zone {rule.name}", **base))
            if rule.min_vehicle_distance_m is not None:
                close = [x for x in analysis.proximity
                         if x.person_id == p.id and x.distance_m < rule.min_vehicle_distance_m]
                if close:
                    d = min(x.distance_m for x in close)
                    out.append(Violation(kind="vehicle_proximity",
                                         detail=f"engin à {_fr(f'{d:.1f}')} m (minimum "
                                                f"{_fr(f'{rule.min_vehicle_distance_m:g}')} m) · zone {rule.name}",
                                         **base))
        if rule.max_persons is not None and len(people) > rule.max_persons:
            out.append(Violation(rule_id=rule.id, kind="capacity", subject="zone",
                                 detail=f"{len(people)} personnes dans la zone {rule.name} (maximum {rule.max_persons})"))
    return out


def zone_checks(rules: list[ZoneRule], analysis: AnalyzeResponse, at: datetime, tz: ZoneInfo,
                found: list[Violation]) -> dict[str, tuple[int, int]]:
    """Per active rule: (persons inside the zone, persons inside breaking a person rule) on this analysis."""
    out = {}
    for rule in rules:
        if not rule.enabled or not is_active(rule.active_hours, at, tz):
            continue
        inside_n = sum(1 for p in analysis.persons if inside(foot_point(p.box), rule.polygon))
        bad = {v.subject for v in found if v.rule_id == rule.id and v.kind != "capacity"}
        out[rule.id] = (inside_n, len(bad))
    return out
