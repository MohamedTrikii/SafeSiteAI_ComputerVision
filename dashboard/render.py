"""Drawing and alert helpers shared by the image, video and live modes. No Streamlit here."""

from PIL import Image, ImageDraw, ImageFont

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


ITEM_FR = {"helmet": "casque", "vest": "gilet", "gloves": "gants", "goggles": "lunettes", "boots": "chaussures",
           "mask": "masque"}
LEVEL_FR = {"danger": "danger", "warning": "attention"}
TYPE_FR = {"PPE": "EPI", "Vehicle": "Engin", "Zone": "Zone", "Hazard": "Risque", "Behaviour": "Comportement"}


def _items(items: list[str]) -> str:
    return " et ".join(ITEM_FR.get(i, i) for i in items)


def alerts_of(res: dict) -> list[dict]:
    """One row per alert in an AnalyzeResponse, most severe first (keys: level, type, message)."""
    rows = []
    for x in res["ppe"]:
        # missing / not_seen: contract 0.3.0, filled by a model that tells the items apart (v2 and later)
        if x["status"] == "non_compliant":
            what = _items(x.get("missing") or []) or "casque ou gilet"
            rows.append({"level": "danger", "type": "PPE", "message": f"personne {x['person_id']} : {what} manquant"})
        elif x["status"] == "to_verify":
            what = _items(x.get("not_seen") or [])
            rows.append({"level": "warning", "type": "PPE",
                         "message": f"personne {x['person_id']} : " + (f"{what} non vu, à vérifier" if what
                                                                        else "EPI à vérifier")})
    for x in res["proximity"]:
        if x["level"] != "safe":
            rows.append({"level": x["level"], "type": "Vehicle",
                         "message": f"personne {x['person_id']} à {x['distance_m']} m de l'engin {x['vehicle_id']}"})
    for z in res["zones"]:
        if z["alert"]:
            msg = (f"{z['count']} personne(s) en zone interdite" if z["type"] == "forbidden"
                   else f"{z['count']} personne(s), maximum {z['max']}")
            rows.append({"level": "danger" if z["type"] == "forbidden" else "warning", "type": "Zone",
                         "message": f"{z['zone']} : {msg}"})
    for h in res.get("hazards", []):
        rows.append({"level": h["level"], "type": "Hazard", "message": f"{h['label']} ({h['score']:.2f})"})
    for b in res.get("behaviors", []):
        who = f"personne {b['person_id']}" if b.get("person_id") is not None else "non attribué"
        rows.append({"level": "warning", "type": "Behaviour", "message": f"{who} : {b['label']}"})
    return sorted(rows, key=lambda r: LEVEL_RANK.get(r["level"], 2))


def table(rows: list[dict]) -> list[dict]:
    """Alert or event rows with French column names and values, for display."""
    out = []
    for r in rows:
        row = {"Heure": r["time"]} if "time" in r else {}
        row.update({"Niveau": LEVEL_FR.get(r["level"], r["level"]), "Type": TYPE_FR.get(r["type"], r["type"]),
                    "Message": r["message"]})
        out.append(row)
    return out


def counters(res: dict) -> dict[str, int]:
    return {
        "Personnes": len(res["persons"]),
        "Sans EPI": sum(1 for x in res["ppe"] if x["status"] == "non_compliant"),
        "Danger engin": sum(1 for x in res["proximity"] if x["level"] == "danger"),
        "Zones en alerte": sum(1 for x in res["zones"] if x["alert"]),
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
        label = f"personne {p['id']}" if p.get("track_id") is None else f"personne {p['id']} #{p['track_id']}"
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


# Parts of an AnalyzeResponse and the services they come from: a part is simulated when one of them is a stub.
PART_SERVICES = {
    "persons": {"person"},
    "ppe": {"person"},
    "zones": {"person"},
    "identities": {"person", "face-id"},
    "vehicles": {"vehicle"},
    "proximity": {"person", "vehicle"},
    "hazards": {"fire"},
    "behaviors": {"person", "behavior"},
}


def real_only(res: dict, stubs: frozenset[str] | set[str]) -> dict:
    """Copy of an AnalyzeResponse without the parts computed from placeholder (stub) services."""
    out = dict(res)
    for part, services in PART_SERVICES.items():
        if part in out and services & set(stubs):
            out[part] = [] if part != "zones" else [{**z, "count": 0, "alert": False} for z in out[part]]
    return out


# ---------------------------------------------------------------- page Test PPE (ppe-service alone)
PPE_NAMES = {  # (label, item) -> (French name, ASCII label drawn on the image)
    ("PPE", "helmet"): ("casque porté", "casque"),
    ("No-PPE", "helmet"): ("tête nue (casque absent)", "SANS CASQUE"),
    ("PPE", "vest"): ("gilet porté", "gilet"),
    ("No-PPE", "vest"): ("gilet absent", "SANS GILET"),
}


def ppe_detections(res: dict) -> list[dict]:
    """Rows of a PPEDetectResponse for one whole-image person, highest score first."""
    rows = []
    for r in res["ppe"]:
        for d in r["detections"]:
            name, _ = PPE_NAMES.get((d["label"], d.get("item")), (f"{d['label']} {d.get('item') or ''}".strip(), ""))
            rows.append({"Détection": name, "Infraction": d["label"] == "No-PPE", "Score": round(d["score"], 3),
                         "Boîte (px)": [round(v) for v in d["box"]]})
    return sorted(rows, key=lambda x: (not x["Infraction"], -x["Score"]))


def ppe_counts(res: dict) -> dict[str, int]:
    dets = [d for r in res["ppe"] for d in r["detections"]]
    n = lambda label, item: sum(1 for d in dets if d["label"] == label and d.get("item") == item)  # noqa: E731
    return {"Casques": n("PPE", "helmet"), "Têtes nues": n("No-PPE", "helmet"),
            "Gilets": n("PPE", "vest"), "Gilets absents": n("No-PPE", "vest")}


def draw_ppe(img: Image.Image, res: dict) -> Image.Image:
    """Copy of img with each PPE box: green when worn, red when missing, with its score."""
    canvas = img.copy()
    d = ImageDraw.Draw(canvas)
    width = max(2, round(min(img.size) / 250))
    try:
        font = ImageFont.load_default(size=max(12, round(min(img.size) / 30)))
    except TypeError:                                     # Pillow < 10.1: fixed-size default font
        font = ImageFont.load_default()
    for r in res["ppe"]:
        for det in r["detections"]:
            color = COLORS[det["label"]]
            _, text = PPE_NAMES.get((det["label"], det.get("item")), ("", det["label"]))
            x0, y0, x1, y1 = det["box"]
            d.rectangle((x0, y0, x1, y1), outline=color, width=width)
            label = f"{text} {det['score']:.2f}"
            tb = d.textbbox((x0, y0), label, font=font)
            ty = y0 - (tb[3] - tb[1]) - 4 if y0 > (tb[3] - tb[1]) + 4 else y1 + 2
            d.rectangle((x0, ty, x0 + tb[2] - tb[0] + 6, ty + tb[3] - tb[1] + 4), fill=color)
            d.text((x0 + 3, ty + 1), label, fill=(255, 255, 255), font=font)
    return canvas
