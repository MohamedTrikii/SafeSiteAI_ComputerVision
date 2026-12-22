"""SafeSiteAI HSE console (V1, Streamlit): Alerts, Cameras and zones, Indicators, Notifications, Sources, Test PPE (#28, #27).

CRISP-DM phase 6, deployment: see docs/report/02-ppe-module.md, section 2.11.
"""

import streamlit as st

st.set_page_config(page_title="SafeSiteAI · Console HSE", layout="wide")

with st.sidebar:
    st.text_input("Responsable", key="user_name", placeholder="nom.prenom",
                  help="Enregistré avec chaque décision et dans l'historique des alertes.")

nav = st.navigation([
    st.Page("views/alerts.py", title="Alertes", icon=":material/notifications:", default=True),
    st.Page("views/cameras.py", title="Caméras et zones", icon=":material/videocam:"),
    st.Page("views/indicateurs.py", title="Indicateurs", icon=":material/monitoring:"),
    st.Page("views/notifications.py", title="Notifications", icon=":material/send:"),
    st.Page("views/sources.py", title="Sources", icon=":material/upload:"),
    st.Page("views/ppe_test.py", title="Test PPE", icon=":material/engineering:"),
])
nav.run()
