"""HSE console: labels in French and indicators (pure functions, tested in tests/test_indicators.py).

Indicators (product vision 5.6) and their role in CRISP-DM phase 6 (report, section 2.11):
* compliance rate per zone / camera / day: share of the persons checked in a zone who broke none of its rules;
* field precision: share of the alerts judged by a manager that were true violations. It measures the model on the
  real site; a drop calls for new annotated data (export P15, back to CRISP-DM phases 2 and 3);
* reaction time: from the alert being raised to the manager's decision.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from statistics import mean, median

STATUS = {"new": "Nouvelle", "escalated": "Escaladée", "seen": "Vue", "confirmed": "Confirmée",
          "rejected": "Rejetée", "closed": "Clôturée"}
KIND = {"missing_ppe": "EPI manquant", "forbidden_zone": "Zone interdite", "capacity": "Capacité dépassée",
        "vehicle_proximity": "Engin trop proche"}
SEVERITY = {"danger": "Danger", "warning": "Avertissement"}
ACTION = {"verbal_reminder": "Rappel oral", "task_stopped": "Arrêt de la tâche", "ppe_provided": "EPI fourni",
          "training": "Formation", "other": "Autre"}
REASON = {"ppe_worn": "EPI bien porté", "not_a_person": "Pas une personne", "outside_zone": "Hors zone",
          "blurry_image": "Image floue", "other": "Autre"}
ITEM = {"helmet": "Casque", "vest": "Gilet", "gloves": "Gants", "goggles": "Lunettes", "boots": "Bottes",
        "mask": "Masque"}
DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]

OPEN = ("new", "escalated", "seen")          # waiting for a decision or a closing
JUDGED = ("confirmed", "closed", "rejected")


def queue(alerts: list[dict]) -> list[dict]:
    """Alert queue: open alerts first, danger before warning, escalated before new, newest first."""
    rank_status = {"escalated": 0, "new": 1, "seen": 2}
    def key(a):
        open_ = a["status"] in OPEN
        return (not open_, a["severity"] != "danger", rank_status.get(a["status"], 3),
                -datetime.fromisoformat(a["confirmed_at"]).timestamp())
    return sorted(alerts, key=key)


def _rate(checks: int, bad: int) -> float | None:
    return None if not checks else round(1 - bad / checks, 4)


def compliance(stats: list[dict], by: str, names: dict[str, str] | None = None) -> list[dict]:
    """Compliance rate grouped by "camera_id", "rule_id" or "day", from GET /v1/stats rows."""
    names = names or {}
    acc = defaultdict(lambda: [0, 0, 0])
    for s in stats:
        a = acc[s[by]]
        a[0] += s["analyses"]
        a[1] += s["person_checks"]
        a[2] += s["violations"]
    return [{"group": names.get(k, k), "analyses": a[0], "persons_checked": a[1], "violations": a[2],
             "compliance_rate": _rate(a[1], a[2])} for k, a in sorted(acc.items())]


def field_precision(alerts: list[dict], names: dict[str, str] | None = None) -> list[dict]:
    """Per camera, then in total: judged alerts, true violations, false alarms, share of true violations."""
    names = names or {}
    acc = defaultdict(lambda: [0, 0])
    for a in alerts:
        if a["status"] in JUDGED:
            true = a["status"] != "rejected"
            for k in (a["camera_id"], "__all__"):
                acc[k][0 if true else 1] += 1
    rows = []
    for k, (true, false) in sorted(acc.items(), key=lambda kv: (kv[0] == "__all__", kv[0])):
        rows.append({"camera": "Toutes" if k == "__all__" else names.get(k, k), "judged": true + false,
                     "true_violations": true, "false_alarms": false, "field_precision": round(true / (true + false), 4)})
    return rows


def false_alarm_reasons(alerts: list[dict]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for a in alerts:
        if a["status"] == "rejected" and a.get("decision"):
            out[REASON.get(a["decision"]["reason"], a["decision"]["reason"])] += 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def reaction_minutes(alerts: list[dict]) -> dict | None:
    """Minutes from the alert being raised to the decision, for decided alerts."""
    mins = [(datetime.fromisoformat(a["decision"]["at"]) - datetime.fromisoformat(a["confirmed_at"])).total_seconds()
            / 60 for a in alerts if a.get("decision")]
    if not mins:
        return None
    return {"decided": len(mins), "mean_min": round(mean(mins), 1), "median_min": round(median(mins), 1),
            "max_min": round(max(mins), 1)}


def parse_points(text: str) -> list[list[float]]:
    """Polygon typed as "x,y; x,y; x,y" (pixels). Raises ValueError with a readable message."""
    pts = []
    for part in [p for p in text.replace("\n", ";").split(";") if p.strip()]:
        try:
            x, y = (float(v) for v in part.split(","))
        except ValueError:
            raise ValueError(f"point « {part.strip()} » : écrire x,y (pixels), points séparés par ;") from None
        pts.append([x, y])
    if len(pts) < 3:
        raise ValueError("une zone a au moins 3 points")
    return pts
