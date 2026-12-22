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
st.caption(f"Le vrai modèle EPI (v2) sur une image : casques et gilets, portés ou absents · {PPE_SERVICE_URL}")

with st.expander("Ce que le modèle voit, et ses limites"):
    st.markdown(
        "* **Vert** : équipement porté. **Rouge** : équipement absent (tête nue, pas de gilet). Le chiffre est la "
        "confiance du modèle (0 à 1).\n"
        "* Le modèle cherche sur toute l'image, sans détecter les personnes : il compte des équipements, pas des "
        "ouvriers.\n"
        "* Il rate plus souvent les têtes très petites (moins de 16 px), les ouvriers de dos et les casquettes "
        "prises pour des casques : voir `docs/ppe-model.md`.\n"
        "* Environ 3 à 7 s par image sur un PC portable.")

source, upload = st.columns([1, 3])
how = source.radio("Image", ["Téléverser", "Photo webcam"])
img, filename = None, "image.jpg"
with upload:
    if how == "Téléverser":
        uploaded = st.file_uploader("Image du chantier (jpg, png)", type=["jpg", "jpeg", "png"])
        if uploaded is not None:
            img, filename = Image.open(uploaded).convert("RGB"), uploaded.name
    else:
        shot = st.camera_input("Prendre une photo")
        if shot is not None:
            img = Image.open(shot).convert("RGB")

if img is None:
    st.info("Choisissez une image de chantier pour lancer la détection.")
    st.stop()

# a new image clears the previous result
key = (filename, img.size)
if st.session_state.get("ppe_key") != key:
    st.session_state.pop("ppe_res", None)
    st.session_state["ppe_key"] = key

if st.button("Détecter les EPI", type="primary", icon=":material/search:"):
    try:
        with st.spinner("Détection en cours (3 à 7 s)..."):
            st.session_state["ppe_res"] = ppe_service().detect(img, filename)
    except AnalyzeError as e:
        st.error(str(e))
        st.stop()

res = st.session_state.get("ppe_res")
if res is None:
    st.image(img, caption=f"{filename} · {img.width} × {img.height} px", width=480)
    st.stop()

rows = ppe_detections(res)
violations = [r for r in rows if r["Infraction"]]
if violations:
    st.error(f"**Infraction : {len(violations)} équipement(s) manquant(s)** · "
             + ", ".join(sorted({r['Détection'] for r in violations})), icon=":material/warning:")
elif rows:
    st.success("**Conforme** : aucun équipement manquant détecté", icon=":material/verified:")
else:
    st.warning("**Rien détecté** : aucune personne visible, ou trop petite pour le modèle", icon=":material/help:")

left, right = st.columns([3, 2], gap="large")
left.image(draw_ppe(img, res), width="stretch",
           caption=f"{filename} · {res['processing_ms'] / 1000:.1f} s · vert : porté · rouge : absent")
with right:
    counts = ppe_counts(res)
    a, b = st.columns(2)
    a.metric("Casques", counts["Casques"])
    b.metric("Têtes nues", counts["Têtes nues"])
    c, d = st.columns(2)
    c.metric("Gilets", counts["Gilets"])
    d.metric("Gilets absents", counts["Gilets absents"])
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch",
                     column_config={"Infraction": st.column_config.CheckboxColumn("Infraction"),
                                    "Score": st.column_config.ProgressColumn("Confiance", min_value=0.0,
                                                                             max_value=1.0, format="%.2f"),
                                    "Boîte (px)": None})
    with st.expander("JSON brut"):
        st.json(res)
