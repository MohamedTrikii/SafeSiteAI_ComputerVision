"""Placeholder filter (Sources) and PPE drawing (Test PPE)."""

from PIL import Image

from render import alerts_of, counters, draw_ppe, ppe_counts, ppe_detections, real_only, table

STUB_RES = {
    "image_id": "x", "processing_ms": 10,
    "persons": [{"id": 1, "box": [100, 150, 220, 480], "score": 0.92, "track_id": 1}],
    "ppe": [{"person_id": 1, "status": "to_verify", "detections": [], "missing": [], "not_seen": ["helmet"]}],
    "vehicles": [{"id": 1, "label": "truck", "box": [0, 0, 10, 10], "score": 0.9}],
    "proximity": [{"person_id": 1, "vehicle_id": 1, "distance_m": 0.45, "level": "danger"}],
    "zones": [{"zone": "machinery_area", "type": "forbidden", "count": 1, "max": None, "alert": True}],
    "identities": [], "warnings": [],
    "hazards": [{"label": "smoke", "box": [0, 0, 5, 5], "score": 0.66, "level": "warning"}],
    "behaviors": [{"person_id": 1, "label": "phone", "box": [0, 0, 5, 5], "score": 0.8}],
}

PPE_RES = {"image_id": "y", "processing_ms": 3000, "ppe": [{"person_id": 1, "status": "non_compliant",
           "missing": ["helmet"], "not_seen": ["vest"], "detections": [
               {"label": "PPE", "item": "helmet", "box": [10, 10, 60, 60], "score": 0.999},
               {"label": "No-PPE", "item": "helmet", "box": [120, 20, 170, 80], "score": 0.99}]}]}


def test_real_only_hides_every_stub_part():
    stubs = {"person", "vehicle", "behavior", "fire", "face-id"}
    res = real_only(STUB_RES, stubs)
    assert alerts_of(res) == []
    assert counters(res) == {"Personnes": 0, "Sans EPI": 0, "Danger engin": 0, "Zones en alerte": 0}
    assert res["zones"][0]["zone"] == "machinery_area"          # the polygon stays, its fake count does not
    assert len(alerts_of(STUB_RES)) == 5                          # the input is not changed


def test_real_only_keeps_real_services():
    res = real_only(STUB_RES, {"fire"})                           # only the fire service is a stub
    assert {a["type"] for a in alerts_of(res)} == {"PPE", "Vehicle", "Zone", "Behaviour"}
    assert real_only(STUB_RES, set()) == STUB_RES


def test_ppe_rows_counts_and_drawing():
    rows = ppe_detections(PPE_RES)
    assert [r["Détection"] for r in rows] == ["tête nue (casque absent)", "casque porté"]   # violations first
    assert ppe_counts(PPE_RES) == {"Casques": 1, "Têtes nues": 1, "Gilets": 0, "Gilets absents": 0}
    img = Image.new("RGB", (200, 120), (255, 255, 255))
    out = draw_ppe(img, PPE_RES)
    assert out.getpixel((120, 50)) == (239, 68, 68)               # red box on the bare head
    assert out.getpixel((10, 40)) == (34, 197, 94)                # green box on the helmet
    assert img.getpixel((120, 50)) == (255, 255, 255)             # original untouched


def test_french_table():
    rows = table(alerts_of(STUB_RES))
    assert rows[0] == {"Niveau": "danger", "Type": "Engin", "Message": "personne 1 à 0.45 m de l'engin 1"}
    assert {"Niveau": "attention", "Type": "EPI", "Message": "personne 1 : casque non vu, à vérifier"} in rows
    assert table([{"time": "00:01.0", **alerts_of(STUB_RES)[0]}])[0]["Heure"] == "00:01.0"
