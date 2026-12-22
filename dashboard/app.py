"""SafeSiteAI HSE console (V1, Streamlit): Alerts, Cameras and zones, Indicators, Notifications, Sources, Test PPE (#28, #27).

CRISP-DM phase 6, deployment: see docs/report/02-ppe-module.md, section 2.11.
"""

import streamlit as st

st.set_page_config(page_title="SafeSiteAI · Console HSE", layout="wide")

import common

SIMULATED_FR = {"person": "personnes", "vehicle": "engins", "behavior": "comportements", "fire": "feu / fumée",
                "face-id": "identification"}

with st.sidebar:
    st.markdown("### :material/health_and_safety: SafeSiteAI")
    st.caption("Console HSE · surveillance des chantiers")
    st.text_input("Responsable", key="user_name", placeholder="nom.prenom",
                  help="Enregistré avec chaque décision et dans l'historique des alertes.")
    with st.expander("État des services", expanded=False):
        for name, up in common.service_status().items():
            st.markdown(f":{'green' if up else 'red'}[●] {name}" + ("" if up else " · arrêté"))
        if common.SIMULATED:
            st.markdown(":orange[●] Simulés : " + ", ".join(SIMULATED_FR.get(s, s) for s in sorted(common.SIMULATED)))

nav = st.navigation([
    st.Page("views/alerts.py", title="Alertes", icon=":material/notifications:", default=True),
    st.Page("views/cameras.py", title="Caméras et zones", icon=":material/videocam:"),
    st.Page("views/indicateurs.py", title="Indicateurs", icon=":material/monitoring:"),
    st.Page("views/notifications.py", title="Notifications", icon=":material/send:"),
    st.Page("views/sources.py", title="Sources", icon=":material/upload:"),
    st.Page("views/ppe_test.py", title="Test PPE", icon=":material/engineering:"),
])
nav.run()
