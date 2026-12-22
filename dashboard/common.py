"""Shared by the console pages: service clients and the manager's name (decisions and audit trail)."""

import os

import requests
import streamlit as st

from client import Orchestrator, PPEService
from console_client import Console, ConsoleError, Unreachable

ORCHESTRATOR_URL = os.getenv("ORCHESTRATOR_URL", "http://localhost:8000").rstrip("/")
ALERT_SERVICE_URL = os.getenv("ALERT_SERVICE_URL", "http://localhost:8007").rstrip("/")
CAMERA_WORKER_URL = os.getenv("CAMERA_WORKER_URL", "http://localhost:8009").rstrip("/")
NOTIFIER_URL = os.getenv("NOTIFIER_URL", "http://localhost:8008").rstrip("/")
PPE_SERVICE_URL = os.getenv("PPE_SERVICE_URL", "http://localhost:8002").rstrip("/")
# Services still answering with fixed placeholder results (stubs): their alerts are hidden by default in Sources.
# Remove a name when its real model is deployed; empty = every service is real.
SIMULATED = frozenset(s.strip() for s in os.getenv("SIMULATED_SERVICES", "person,vehicle,behavior,fire,face-id")
                      .split(",") if s.strip())


@st.cache_resource
def console() -> Console:
    return Console(ALERT_SERVICE_URL, CAMERA_WORKER_URL, NOTIFIER_URL)


@st.cache_resource
def orchestrator() -> Orchestrator:
    return Orchestrator(ORCHESTRATOR_URL)


@st.cache_resource
def ppe_service() -> PPEService:
    return PPEService(PPE_SERVICE_URL)


def user() -> str:
    """Name written in every decision and in the audit trail (accounts and roles come with V2)."""
    return st.session_state.get("user_name", "").strip() or "console"


SERVICES = {   # shown in the sidebar: name -> health URL
    "Modèle EPI": f"{PPE_SERVICE_URL}/health",
    "Orchestrateur": f"{ORCHESTRATOR_URL}/health",
    "Alertes": f"{ALERT_SERVICE_URL}/health",
    "Caméras": f"{CAMERA_WORKER_URL}/health",
    "Notifications": f"{NOTIFIER_URL}/health",
}


@st.cache_data(ttl=30, show_spinner=False)
def service_status() -> dict[str, bool]:
    """Which console services answer (checked at most every 30 s)."""
    up = {}
    for name, url in SERVICES.items():
        try:
            up[name] = requests.get(url, timeout=1).ok
        except requests.RequestException:
            up[name] = False
    return up


def stop_on(e: ConsoleError) -> None:
    """Show why the page cannot load and stop it. A service that is not started gets an explanation, not an error."""
    if isinstance(e, Unreachable):
        with st.container(border=True):
            st.markdown("#### :material/power_off: Cette page a besoin de la console complète")
            st.markdown(f"{e}\n\nLancez **`start.bat docker`** (Docker Desktop ouvert) pour les alertes, les caméras, "
                        "les indicateurs et les notifications. Le modèle EPI seul fonctionne sans Docker :")
            st.page_link("views/ppe_test.py", label="Ouvrir Test PPE", icon=":material/engineering:")
    else:
        st.error(str(e))
    st.stop()
