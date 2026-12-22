"""Console page Test PPE: the real PPE model (ppe-service, model v2) on one image, without the other services.

While the person detector is still a placeholder (fixed boxes), the full analysis in Sources cannot show what the
PPE model sees. This page sends the image straight to ppe-service with one "person" covering the whole image, so
every helmet, vest, bare head and missing vest the model keeps comes back, at the model's own thresholds.
"""

import streamlit as st
from PIL import Image

from client import AnalyzeError
from common import PPE_SERVICE_URL, ppe_service
from render import draw_ppe, ppe_counts, ppe_detections

st.title("Test PPE")
st.caption(f"Modèle PPE réel (ppe-service, modèle v2), sans détection de personnes · {PPE_SERVICE_URL}")
st.info("Casque et gilet, portés ou absents, détectés sur toute l'image aux seuils du modèle. Un ouvrier de dos "
        "ou à moins de 16 px de tête peut être manqué (voir docs/ppe-model.md). Environ 3 s par image sur CPU.")

how = st.radio("Image", ["Téléverser", "Photo webcam"], horizontal=True)
img, filename = None, "image.jpg"
if how == "Téléverser":
    uploaded = st.file_uploader("Image du chantier", type=["jpg", "jpeg", "png"])
    if uploaded is not None:
        img, filename = Image.open(uploaded).convert("RGB"), uploaded.name
else:
    shot = st.camera_input("Prendre une photo")
    if shot is not None:
        img = Image.open(shot).convert("RGB")

if img is not None and st.button("Détecter les EPI", type="primary"):
    try:
        with st.spinner("Détection..."):
            res = ppe_service().detect(img, filename)
    except AnalyzeError as e:
        st.error(str(e))
        st.stop()
    left, right = st.columns([3, 2])
    left.image(draw_ppe(img, res), width="stretch")
    left.caption(f"{res['processing_ms']:.0f} ms · vert : porté · rouge : absent")
    with right:
        for col, (label, value) in zip(st.columns(4), ppe_counts(res).items()):
            col.metric(label, value)
        rows = ppe_detections(res)
        missing = [r["Détection"] for r in rows if r["Infraction"]]
        if missing:
            st.error(f"Infraction : {len(missing)} équipement(s) manquant(s)")
        elif rows:
            st.success("Aucun équipement manquant détecté")
        else:
            st.warning("Aucun casque ni gilet détecté : aucune personne visible, ou trop petite pour le modèle")
        if rows:
            st.dataframe(rows, hide_index=True)
    with st.expander("JSON brut"):
        st.json(res)
