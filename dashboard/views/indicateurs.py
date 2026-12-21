"""Console page Indicators: compliance rate per zone / camera / day, field precision, reaction time.

Field precision is the CRISP-DM monitoring indicator of phase 6 (report, section 2.11): the share of judged alerts
that were true violations. A drop means the site's images drift from the training data: export the judged alerts
(P15) and go back to data preparation.
"""

from datetime import date, timedelta

import streamlit as st

from common import console
from console_client import ConsoleError
from indicators import compliance, false_alarm_reasons, field_precision, reaction_minutes

st.title("Indicateurs")
api = console()

days = st.radio("Période", [7, 28, 90], index=1, horizontal=True, format_func=lambda d: f"{d} derniers jours")
since = date.today() - timedelta(days=days - 1)
try:
    stats = api.stats(since)
    alerts = [a for a in api.alerts(limit=1000) if a["confirmed_at"][:10] >= since.isoformat()]
    cams = api.cameras()
    cam_names = {c["id"]: c["name"] for c in cams}
    rule_names = {r["id"]: f"{r['name']} ({c['name']})" for c in cams for r in api.rules(c["id"])}
except ConsoleError as e:
    st.error(str(e))
    st.stop()


def pct(x):
    return "—" if x is None else f"{100 * x:.1f} %"


total = compliance(stats, "camera_id")
checks = sum(r["persons_checked"] for r in total)
bad = sum(r["violations"] for r in total)
precision = field_precision(alerts, cam_names)
reaction = reaction_minutes(alerts)
m1, m2, m3, m4 = st.columns(4)
m1.metric("Conformité", pct(None if not checks else 1 - bad / checks), help="Personnes contrôlées dans une zone "
          "sans infraction à ses règles, sur la période.")
m2.metric("Précision terrain", pct(precision[-1]["field_precision"]) if precision else "—",
          help="Part des alertes jugées qui étaient de vraies infractions. C'est la mesure du modèle sur ce chantier.")
m3.metric("Alertes", len(alerts))
m4.metric("Délai de décision (médiane)", f"{reaction['median_min']} min" if reaction else "—")

if not stats and not alerts:
    st.info("Pas encore de données sur la période : elles arrivent avec les analyses des caméras connectées.")
    st.stop()

st.subheader("Conformité")
tab_zone, tab_cam, tab_day = st.tabs(["Par zone", "Par caméra", "Par jour"])
cols = {"group": "", "analyses": "Analyses", "persons_checked": "Personnes contrôlées", "violations": "Infractions",
        "compliance_rate": "Conformité"}


def table(rows, first):
    st.dataframe([{(first if k == "group" else cols[k]): (pct(v) if k == "compliance_rate" else v)
                   for k, v in r.items()} for r in rows], hide_index=True)


with tab_zone:
    table(compliance(stats, "rule_id", rule_names), "Zone")
with tab_cam:
    table(compliance(stats, "camera_id", cam_names), "Caméra")
with tab_day:
    per_day = compliance(stats, "day")
    if per_day:
        st.line_chart({r["group"]: r["compliance_rate"] for r in per_day}, y_label="Conformité")
    table(per_day, "Jour")

st.subheader("Précision terrain")
if precision:
    st.dataframe([{"Caméra": r["camera"], "Alertes jugées": r["judged"], "Vraies infractions": r["true_violations"],
                   "Fausses alertes": r["false_alarms"], "Précision terrain": pct(r["field_precision"])}
                  for r in precision], hide_index=True)
    reasons = false_alarm_reasons(alerts)
    if reasons:
        st.caption("Raisons des fausses alertes")
        st.bar_chart(reasons, horizontal=True)
    if precision[-1]["field_precision"] < 0.7 and precision[-1]["judged"] >= 20:
        st.warning("Précision terrain sous 70 % : exporter les alertes jugées pour réentraîner le modèle "
                   "(retour à la préparation des données, CRISP-DM).")
else:
    st.caption("Aucune alerte jugée sur la période.")

st.subheader("Délai de décision")
if reaction:
    st.markdown(f"{reaction['decided']} alertes décidées · moyenne {reaction['mean_min']} min · médiane "
                f"{reaction['median_min']} min · maximum {reaction['max_min']} min")
else:
    st.caption("Aucune décision sur la période.")
