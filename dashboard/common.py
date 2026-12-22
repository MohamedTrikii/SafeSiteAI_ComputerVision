"""Shared by the console pages: service clients and the manager's name (decisions and audit trail)."""

import os

import streamlit as st

from client import Orchestrator, PPEService
from console_client import Console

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
