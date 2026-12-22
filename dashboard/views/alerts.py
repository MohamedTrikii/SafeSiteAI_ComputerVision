"""Console page Alerts: queue sorted by severity, evidence, decision (true violation + action / false alarm + reason).

Each decision goes to alert-service with the manager's name; the audit trail keeps who decided what and when.
In-app notification (#27): every 15 s the page checks for new alerts, shows a toast and refreshes the queue.
``?alert=<id>`` (link of the e-mails) opens that alert.
"""

from datetime import datetime, timezone

import streamlit as st

from common import console, user
from console_client import ConsoleError
from indicators import ACTION, ITEM, KIND, OPEN, REASON, SEVERITY, STATUS, queue

st.title("Alertes")
api = console()


@st.fragment(run_every=15)
def watch_new_alerts():
    """In-app channel: a toast and a refreshed queue when a new alert arrives."""
    try:
        ids = {a["id"] for a in api.alerts(status="new", limit=200)}
    except ConsoleError:
        return
    known = st.session_state.get("known_alerts")
    st.session_state.known_alerts = ids | (known or set())
    if known is not None and ids - known:
        st.session_state.new_alerts_toast = len(ids - known)
        st.rerun(scope="app")


watch_new_alerts()
if n_new := st.session_state.pop("new_alerts_toast", None):
    st.toast(f"{n_new} nouvelle(s) alerte(s)", icon="🚨")

c1, c2, c3 = st.columns([2, 2, 1])
show = c1.radio("Afficher", ["À traiter", "Toutes"], horizontal=True)
severity = c2.radio("Gravité", ["Toutes", "Danger", "Avertissement"], horizontal=True)
if c3.button("Actualiser", icon=":material/refresh:"):
    st.rerun()

try:
    alerts = api.alerts(limit=500, severity={"Danger": "danger", "Avertissement": "warning"}.get(severity))
    cams = {c["id"]: c["name"] for c in api.cameras()}
except ConsoleError as e:
    st.error(str(e))
    st.stop()

if show == "À traiter":
    alerts = [a for a in alerts if a["status"] in OPEN]
alerts = queue(alerts)
n_danger = sum(1 for a in alerts if a["status"] in OPEN and a["severity"] == "danger")
m1, m2, m3 = st.columns(3)
m1.metric("À traiter", sum(1 for a in alerts if a["status"] in OPEN))
m2.metric("Dont danger", n_danger)
m3.metric("Escaladées", sum(1 for a in alerts if a["status"] == "escalated"))
if not alerts:
    st.success("Aucune alerte à traiter." if show == "À traiter" else "Aucune alerte.")
    st.stop()


def when(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone().strftime("%d/%m %H:%M:%S")


def label(a: dict) -> str:
    icon = "🔴" if a["severity"] == "danger" else "🟠"
    return (f"{icon} {when(a['confirmed_at'])} · {cams.get(a['camera_id'], a['camera_id'])} · {a['detail']} · "
            f"{STATUS[a['status']]}")


by_id = {a["id"]: a for a in alerts}
wanted = st.query_params.get("alert")
if wanted and wanted not in by_id:
    st.info(f"L'alerte {wanted} n'est plus à traiter : choisissez « Toutes » pour la revoir.")
chosen = st.selectbox("Alerte", list(by_id), format_func=lambda i: label(by_id[i]),
                      index=list(by_id).index(wanted) if wanted in by_id else 0)
a = by_id[chosen]

left, right = st.columns([3, 2])
with left:
    try:
        st.image(api.evidence(a["snapshot"]), caption="Capture annotée", width="stretch")
    except ConsoleError as e:
        st.warning(str(e))
with right:
    if a.get("crop"):
        try:
            st.image(api.evidence(a["crop"]), caption="Gros plan", width=260)
        except ConsoleError:
            pass
    st.markdown(f"**{KIND[a['kind']]}** · {SEVERITY[a['severity']]} · **{STATUS[a['status']]}**")
    if a["missing"]:
        st.markdown("Manque : " + ", ".join(ITEM.get(i, i) for i in a["missing"]))
    st.caption(f"Caméra {cams.get(a['camera_id'], a['camera_id'])} · vue d'abord {when(a['first_seen'])}, "
               f"alerte {when(a['confirmed_at'])}, dernière fois {when(a['last_seen'])}"
               + (f" · personne suivie n° {a['person_track_id']}" if a["person_track_id"] is not None else ""))

    if a["status"] in ("new", "escalated"):
        if st.button("Marquer comme vue"):
            try:
                api.seen(a["id"], user())
                st.rerun()
            except ConsoleError as e:
                st.error(str(e))

    if a["status"] in OPEN:
        st.subheader("Décision")
        verdict = st.radio("Verdict", ["Vraie infraction", "Fausse alerte"], horizontal=True, key=f"v-{a['id']}")
        with st.form(f"decision-{a['id']}"):
            if verdict == "Vraie infraction":
                code = st.selectbox("Action menée", list(ACTION), format_func=ACTION.get)
            else:
                code = st.selectbox("Raison", list(REASON), format_func=REASON.get)
            comment = st.text_input("Commentaire (facultatif)")
            if st.form_submit_button("Enregistrer la décision", type="primary"):
                d = {"verdict": "true_violation" if verdict == "Vraie infraction" else "false_alarm",
                     "comment": comment or None, "by": user(), "at": datetime.now(timezone.utc).isoformat()}
                d["action" if verdict == "Vraie infraction" else "reason"] = code
                try:
                    api.decide(a["id"], d)
                    st.toast("Décision enregistrée")
                    st.rerun()
                except ConsoleError as e:
                    st.error(str(e))
    elif a["status"] == "confirmed":
        d = a["decision"]
        st.info(f"Vraie infraction · {ACTION[d['action']]} · par {d['by']}" + (f" · {d['comment']}" if d["comment"] else ""))
        if st.button("Clôturer (action terminée)", type="primary"):
            try:
                api.close(a["id"], user())
                st.rerun()
            except ConsoleError as e:
                st.error(str(e))
    elif a.get("decision"):
        d = a["decision"]
        what = ACTION.get(d.get("action")) if d["verdict"] == "true_violation" else REASON.get(d.get("reason"))
        st.info(f"{'Vraie infraction' if d['verdict'] == 'true_violation' else 'Fausse alerte'} · {what} · "
                f"par {d['by']}" + (f" · {d['comment']}" if d["comment"] else ""))

with st.expander("Historique (traçabilité)"):
    try:
        st.dataframe([{"Quand": when(h["at"]), "De": STATUS.get(h["from_status"], "—"), "Vers": STATUS[h["to_status"]],
                       "Par": h["by"], "Note": h["note"]} for h in api.history(a["id"])], hide_index=True)
    except ConsoleError as e:
        st.warning(str(e))
