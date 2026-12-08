"""SafeSiteAI dashboard: upload an image, call the orchestrator, show the result."""

import io
import os

import requests
import streamlit as st
from PIL import Image, ImageDraw

ORCHESTRATOR_URL = os.getenv("ORCHESTRATOR_URL", "http://localhost:8000").rstrip("/")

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


def alerts_of(res: dict) -> list[dict]:
    """One row per alert, most severe first."""
    rows = []
    for x in res["ppe"]:
        if x["status"] == "non_compliant":
            rows.append({"level": "danger", "type": "PPE", "message": f"person {x['person_id']}: helmet or vest missing"})
        elif x["status"] == "to_verify":
            rows.append({"level": "warning", "type": "PPE", "message": f"person {x['person_id']}: PPE to verify"})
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
    rank = {"danger": 0, "warning": 1}
    return sorted(rows, key=lambda r: rank.get(r["level"], 2))


st.set_page_config(page_title="SafeSiteAI", layout="wide")
st.title("SafeSiteAI: site safety analysis")
st.caption(f"Orchestrator: {ORCHESTRATOR_URL}")

uploaded = st.file_uploader("Image", type=["jpg", "jpeg", "png"])
use_sample = st.checkbox("No image? Use a blank 1280x720 test frame", value=uploaded is None)

if uploaded is not None and not use_sample:
    img = Image.open(uploaded).convert("RGB")
    filename = uploaded.name
else:
    img = Image.new("RGB", (1280, 720), (40, 44, 52))
    filename = "sample.png"

if st.button("Analyze", type="primary"):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    try:
        with st.spinner("Analyzing..."):
            r = requests.post(
                f"{ORCHESTRATOR_URL}/v1/analyze",
                files={"image": (filename, buf.getvalue(), "image/png")},
                timeout=60,
            )
    except requests.ConnectionError:
        st.error(f"Cannot reach the orchestrator at {ORCHESTRATOR_URL}. Is `docker compose up` running?")
        st.stop()
    except requests.Timeout:
        st.error("The orchestrator did not answer within 60 s. A service may be overloaded.")
        st.stop()
    if not r.ok:
        try:
            detail = r.json().get("detail", r.text)
        except ValueError:
            detail = r.text
        st.error(f"Analysis failed (HTTP {r.status_code}): {detail}")
        st.stop()
    res = r.json()
    try:
        zones_cfg = requests.get(f"{ORCHESTRATOR_URL}/v1/zones", timeout=10).json()
    except (requests.RequestException, ValueError):
        zones_cfg = []
        st.warning("Zone polygons could not be loaded: zones are not drawn.")

    status_by_person = {x["person_id"]: x["status"] for x in res["ppe"]}
    canvas = img.copy()
    draw = ImageDraw.Draw(canvas)
    for z in zones_cfg:
        draw.polygon([tuple(p) for p in z["polygon"]], outline=COLORS[z["type"]], width=3)
    for p in res["persons"]:
        color = PERSON_COLORS.get(status_by_person.get(p["id"]), COLORS["person"])
        draw.rectangle(p["box"], outline=color, width=3)
        draw.text((p["box"][0] + 3, p["box"][1] + 3), f"person {p['id']}", fill=color)
    for r_ in res["ppe"]:
        for d in r_["detections"]:
            draw.rectangle(d["box"], outline=COLORS[d["label"]], width=2)
    for v in res["vehicles"]:
        draw.rectangle(v["box"], outline=COLORS["vehicle"], width=3)
        draw.text((v["box"][0] + 3, v["box"][1] + 3), v["label"], fill=COLORS["vehicle"])

    for h in res.get("hazards", []):
        draw.rectangle(h["box"], outline=COLORS["hazard"], width=3)
        draw.text((h["box"][0] + 3, h["box"][1] + 3), h["label"], fill=COLORS["hazard"])
    for b in res.get("behaviors", []):
        draw.rectangle(b["box"], outline=COLORS["behavior"], width=2)
        draw.text((b["box"][0] + 3, b["box"][1] + 3), b["label"], fill=COLORS["behavior"])

    for w in res.get("warnings", []):
        st.warning(w)

    left, right = st.columns([3, 2])
    left.image(canvas, width="stretch")

    n_noppe = sum(1 for x in res["ppe"] if x["status"] == "non_compliant")
    n_danger = sum(1 for x in res["proximity"] if x["level"] == "danger")
    n_zone = sum(1 for x in res["zones"] if x["alert"])
    c1, c2, c3, c4 = right.columns(4)
    c1.metric("Persons", len(res["persons"]))
    c2.metric("No PPE", n_noppe)
    c3.metric("Danger", n_danger)
    c4.metric("Zone alerts", n_zone)
    right.caption(f"Processed in {res['processing_ms']} ms · image_id {res['image_id']}")

    right.subheader("Alerts")
    alerts = alerts_of(res)
    if alerts:
        right.dataframe(alerts, hide_index=True)
    else:
        right.success("No alert")

    right.subheader("PPE")
    right.dataframe(
        [{"person": x["person_id"], "status": x["status"], "detections": len(x["detections"])}
         for x in res["ppe"]],
        hide_index=True,
    )
    right.subheader("Proximity")
    right.dataframe(res["proximity"], hide_index=True)
    right.subheader("Zones")
    right.dataframe(res["zones"], hide_index=True)

    right.subheader("Innovations")
    right.caption("Fire / smoke, phone / cigarette, face identification")
    right.dataframe(res.get("hazards", []), hide_index=True)
    right.dataframe(res.get("behaviors", []), hide_index=True)
    right.dataframe(res.get("identities", []), hide_index=True)

    with st.expander("Raw JSON"):
        st.json(res)
