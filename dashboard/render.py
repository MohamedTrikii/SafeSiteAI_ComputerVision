"""Drawing and alert helpers shared by the image, video and live modes. No Streamlit here."""

from PIL import Image, ImageDraw

COLORS = {
    "person": (59, 130, 246),
    "PPE": (34, 197, 94),
    "No-PPE": (239, 68, 68),
    "vehicle": (234, 179, 8),
    "forbidden": (239, 68, 68),
    "capacity": (168, 85, 247),
    "hazard": (249, 115, 22),
    "behavior": (236, 72, 153),
}

# Person box colour from the PPE status (no status: COLORS["person"]).
PERSON_COLORS = {
    "compliant": (34, 197, 94),
    "non_compliant": (239, 68, 68),
    "to_verify": (234, 179, 8),
}

LEVEL_RANK = {"danger": 0, "warning": 1}


def alerts_of(res: dict) -> list[dict]:
    """One row per alert in an AnalyzeResponse, most severe first."""
    rows = []
    for x in res["ppe"]:
        # missing / not_seen: contract 0.3.0, filled by a model that tells the items apart (v2 and later)
        if x["status"] == "non_compliant":
            what = " and ".join(x.get("missing") or []) or "helmet or vest"
            rows.append({"level": "danger", "type": "PPE", "message": f"person {x['person_id']}: {what} missing"})
        elif x["status"] == "to_verify":
            what = " and ".join(x.get("not_seen") or [])
            rows.append({"level": "warning", "type": "PPE",
                         "message": f"person {x['person_id']}: " + (f"{what} not seen, to verify" if what else "PPE to verify")})
    for x in res["proximity"]:
        if x["level"] != "safe":
            rows.append({"level": x["level"], "type": "Vehicle",
                         "message": f"person {x['person_id']} at {x['distance_m']} m from vehicle {x['vehicle_id']}"})
    for z in res["zones"]:
        if z["alert"]:
            msg = (f"{z['count']} person(s) in forbidden zone" if z["type"] == "forbidden"
                   else f"{z['count']} person(s), limit {z['max']}")
            rows.append({"level": "danger" if z["type"] == "forbidden" else "warning", "type": "Zone",
                         "message": f"{z['zone']}: {msg}"})
    for h in res.get("hazards", []):
        rows.append({"level": h["level"], "type": "Hazard", "message": f"{h['label']} ({h['score']:.2f})"})
    for b in res.get("behaviors", []):
        who = f"person {b['person_id']}" if b.get("person_id") is not None else "unassigned"
        rows.append({"level": "warning", "type": "Behaviour", "message": f"{who}: {b['label']}"})
    return sorted(rows, key=lambda r: LEVEL_RANK.get(r["level"], 2))


def counters(res: dict) -> dict[str, int]:
    return {
        "Persons": len(res["persons"]),
        "No PPE": sum(1 for x in res["ppe"] if x["status"] == "non_compliant"),
        "Danger": sum(1 for x in res["proximity"] if x["level"] == "danger"),
        "Zone alerts": sum(1 for x in res["zones"] if x["alert"]),
    }


def draw(img: Image.Image, res: dict, zones_cfg: list[dict]) -> Image.Image:
    """Copy of img with zones, persons (coloured by PPE status), PPE, vehicles, hazards and behaviours."""
    status_by_person = {x["person_id"]: x["status"] for x in res["ppe"]}
    canvas = img.copy()
    d = ImageDraw.Draw(canvas)
    for z in zones_cfg:
        d.polygon([tuple(p) for p in z["polygon"]], outline=COLORS[z["type"]], width=3)
    for p in res["persons"]:
        color = PERSON_COLORS.get(status_by_person.get(p["id"]), COLORS["person"])
        label = f"person {p['id']}" if p.get("track_id") is None else f"person {p['id']} #{p['track_id']}"
        d.rectangle(p["box"], outline=color, width=3)
        d.text((p["box"][0] + 3, p["box"][1] + 3), label, fill=color)
    for r in res["ppe"]:
        for det in r["detections"]:
            d.rectangle(det["box"], outline=COLORS[det["label"]], width=2)
    for v in res["vehicles"]:
        d.rectangle(v["box"], outline=COLORS["vehicle"], width=3)
        d.text((v["box"][0] + 3, v["box"][1] + 3), v["label"], fill=COLORS["vehicle"])
    for h in res.get("hazards", []):
        d.rectangle(h["box"], outline=COLORS["hazard"], width=3)
        d.text((h["box"][0] + 3, h["box"][1] + 3), h["label"], fill=COLORS["hazard"])
    for b in res.get("behaviors", []):
        d.rectangle(b["box"], outline=COLORS["behavior"], width=2)
        d.text((b["box"][0] + 3, b["box"][1] + 3), b["label"], fill=COLORS["behavior"])
    return canvas


class EventLog:
    """Turns per-frame alerts into events: an alert is logged when it appears, not on every frame."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self._active: set[tuple[str, str]] = set()

    def update(self, when: str, alerts: list[dict]) -> list[dict]:
        current = {(a["type"], a["message"]): a for a in alerts}
        new = [a for key, a in current.items() if key not in self._active]
        self._active = set(current)
        for a in new:
            self.events.append({"time": when, **a})
        return new
