"""What the notifier says (French, like the console) and the Telegram decision buttons. Pure functions, no I/O.

A Telegram button carries ``callback_data`` (64 bytes at most): ``ok:<alert>`` / ``no:<alert>`` open the second
step, ``a:<action>:<alert>`` / ``r:<reason>:<alert>`` send the decision, ``back:<alert>`` returns to the first step.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

# Same wording as dashboard/indicators.py.
KIND = {"missing_ppe": "EPI manquant", "forbidden_zone": "Zone interdite", "capacity": "Capacité dépassée",
        "vehicle_proximity": "Engin trop proche"}
SEVERITY = {"danger": "🔴 DANGER", "warning": "🟠 Avertissement"}
ACTION = {"verbal_reminder": "Rappel oral", "task_stopped": "Arrêt de la tâche", "ppe_provided": "EPI fourni",
          "training": "Formation", "other": "Autre"}
REASON = {"ppe_worn": "EPI bien porté", "not_a_person": "Pas une personne", "outside_zone": "Hors zone",
          "blurry_image": "Image floue", "other": "Autre"}
ITEM = {"helmet": "casque", "vest": "gilet", "gloves": "gants", "goggles": "lunettes", "boots": "bottes",
        "mask": "masque"}


def text(alert: dict, camera: dict | None, rule: dict | None, event: str, tz: ZoneInfo, link: str = "") -> str:
    """Body of the message: what, where, when, which rule."""
    at = datetime.fromisoformat(alert["confirmed_at"]).astimezone(tz)
    what = KIND.get(alert["kind"], alert["kind"])
    if alert["missing"]:
        what += " : " + ", ".join(ITEM.get(i, i) for i in alert["missing"])
    cam = camera["name"] if camera else alert["camera_id"]
    site = f" ({camera['site']})" if camera and camera.get("site") else ""
    lines = [("⏫ ESCALADE : sans réaction dans le délai\n" if event == "escalated" else "")
             + f"{SEVERITY.get(alert['severity'], alert['severity'])} · {what}",
             f"Caméra : {cam}{site}",
             f"Zone : {rule['name'] if rule else alert['rule_id']}",
             f"Heure : {at:%d/%m/%Y %H:%M:%S}"]
    if alert["kind"] in ("vehicle_proximity", "capacity"):        # distance, head count: not in the lines above
        lines.append(f"Détail : {alert['detail']}")
    if link:
        lines.append(f"Ouvrir dans la console : {link}")
    return "\n".join(lines)


def subject(alert: dict, camera: dict | None, event: str) -> str:
    cam = camera["name"] if camera else alert["camera_id"]
    head = "[ESCALADE] " if event == "escalated" else ""
    return f"{head}SafeSiteAI {SEVERITY.get(alert['severity'], '')} - {KIND.get(alert['kind'], alert['kind'])} - {cam}"


def first_step(alert_id: str) -> dict:
    return {"inline_keyboard": [[{"text": "✅ Vraie infraction", "callback_data": f"ok:{alert_id}"},
                                 {"text": "❌ Fausse alerte", "callback_data": f"no:{alert_id}"}]]}


def second_step(kind: str, alert_id: str) -> dict:
    """kind 'ok': which action was taken; kind 'no': why it is a false alarm."""
    labels, tag = (ACTION, "a") if kind == "ok" else (REASON, "r")
    rows = [[{"text": label, "callback_data": f"{tag}:{code}:{alert_id}"}] for code, label in labels.items()]
    return {"inline_keyboard": rows + [[{"text": "↩ Retour", "callback_data": f"back:{alert_id}"}]]}


def parse(data: str) -> tuple[str, str | None, str] | None:
    """callback_data -> (step, code, alert_id); None when unknown."""
    parts = data.split(":")
    if len(parts) == 2 and parts[0] in ("ok", "no", "back"):
        return parts[0], None, parts[1]
    if len(parts) == 3 and (parts[0] == "a" and parts[1] in ACTION or parts[0] == "r" and parts[1] in REASON):
        return parts[0], parts[1], parts[2]
    return None


def decision(step: str, code: str, by: str, at: datetime) -> dict:
    """Body of POST /v1/alerts/{id}/decision for a final button."""
    if step == "a":
        return {"verdict": "true_violation", "action": code, "by": by, "at": at.isoformat(),
                "comment": "décidé depuis Telegram"}
    return {"verdict": "false_alarm", "reason": code, "by": by, "at": at.isoformat(),
            "comment": "décidé depuis Telegram"}


def outcome(step: str, code: str, by: str) -> str:
    if step == "a":
        return f"✅ Vraie infraction ({ACTION[code]}) : décidé par {by}"
    return f"❌ Fausse alerte ({REASON[code]}) : décidé par {by}"


def matches(recipient: dict, alert: dict, event: str, levels: set[int]) -> bool:
    """Is this recipient told about this alert for this event? (levels: the levels concerned by the event)."""
    return (recipient["enabled"] and recipient["level"] in levels
            and alert["severity"] in recipient["severities"]
            and (not recipient["camera_ids"] or alert["camera_id"] in recipient["camera_ids"])
            and (not recipient["rule_ids"] or alert["rule_id"] in recipient["rule_ids"]))


def levels_for(event: str, recipients: list[dict], alert: dict) -> set[int]:
    """'new' -> level 1. 'escalated' -> the lowest level above 1 that has a recipient for this alert, else level 1
    again (a reminder): an escalation never goes nowhere."""
    if event != "escalated":
        return {1}
    above = sorted({r["level"] for r in recipients if r["level"] > 1 and matches(r, alert, event, {r["level"]})})
    return {above[0]} if above else {1}
