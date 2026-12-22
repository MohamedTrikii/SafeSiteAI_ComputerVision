"""Console page Notifications (#27): who is told about which alert, on which channel; test message; delivery log.

Level 1 receives the new alerts of their cameras / zones; an alert nobody reacts to is escalated to the next level
(delay set on alert-service: ESCALATION_DANGER_S, ESCALATION_WARNING_S).
"""

from datetime import datetime

import streamlit as st

from common import console
from console_client import ConsoleError

LEVEL = {1: "1 · Chef de chantier", 2: "2 · Responsable HSE (escalade)", 3: "3 · Direction (2e escalade)"}
SEV = {"danger": "Danger", "warning": "Avertissement"}
CHANNEL = {"telegram": "Telegram", "email": "E-mail"}
EVENT = {"new": "Nouvelle alerte", "escalated": "Escalade", "test": "Test", "digest": "Résumé quotidien"}

st.title("Notifications")
api = console()

try:
    status = api.notifier_status()
    recipients = api.recipients()
    cameras = api.cameras()
except ConsoleError as e:
    st.error(str(e))
    st.stop()

cam_name = {c["id"]: c["name"] for c in cameras}
c1, c2 = st.columns(2)
c1.metric("Telegram", "actif" if status["telegram"] else "désactivé")
c2.metric("E-mail", "actif" if status["email"] else "désactivé")
if not (status["telegram"] and status["email"]):
    st.caption("Un canal désactivé se règle sur le serveur : TELEGRAM_BOT_TOKEN, SMTP_HOST, SMTP_USER, "
               "SMTP_PASSWORD dans le fichier .env (jamais dans le dépôt), puis `docker compose up -d notifier`.")
if status.get("last_error"):
    st.warning(f"Dernière erreur : {status['last_error']}")

st.subheader("Destinataires")
if recipients:
    st.dataframe([{"Nom": r["name"], "Niveau": LEVEL[r["level"]], "Telegram": r["telegram_chat_id"] or "—",
                   "E-mail": r["email"] or "—",
                   "Caméras": ", ".join(cam_name.get(c, c) for c in r["camera_ids"]) or "toutes",
                   "Zones": len(r["rule_ids"]) or "toutes", "Gravités": ", ".join(SEV[s] for s in r["severities"]),
                   "Actif": "oui" if r["enabled"] else "non"} for r in recipients], hide_index=True)
    by_id = {r["id"]: r for r in recipients}
    rid = st.selectbox("Destinataire", list(by_id), format_func=lambda i: by_id[i]["name"])
    r = by_id[rid]
    b1, b2, b3 = st.columns(3)
    try:
        if b1.button("Envoyer un message de test", icon=":material/send:"):
            for n in api.test_recipient(rid):
                (st.success if n["ok"] else st.error)(f"{CHANNEL[n['channel']]} : "
                                                      f"{'envoyé' if n['ok'] else n['detail']}")
        if b2.button("Désactiver" if r["enabled"] else "Activer"):
            api.edit_recipient(rid, {"enabled": not r["enabled"]})
            st.rerun()
        if b3.button("Supprimer", icon=":material/delete:"):
            api.delete_recipient(rid)
            st.rerun()
    except ConsoleError as e:
        st.error(str(e))
else:
    st.info("Aucun destinataire : ajoutez le chef de chantier (niveau 1) et le responsable HSE (niveau 2).")

with st.expander("Ajouter un destinataire", expanded=not recipients):
    st.caption("Identifiant Telegram : la personne envoie /start au bot SafeSiteAI, qui lui répond avec son "
               "identifiant.")
    cams = st.multiselect("Caméras (vide = toutes)", list(cam_name), format_func=cam_name.get)
    zones = {}
    for c in cams:
        try:
            zones.update({z["id"]: f"{cam_name[c]} · {z['name']}" for z in api.rules(c)})
        except ConsoleError:
            pass
    with st.form("recipient", clear_on_submit=True):
        name = st.text_input("Nom")
        level = st.selectbox("Niveau", list(LEVEL), format_func=LEVEL.get)
        tg = st.text_input("Identifiant Telegram", placeholder="123456789")
        email = st.text_input("E-mail", placeholder="prenom.nom@entreprise.tn")
        rules = st.multiselect("Zones (vide = toutes les zones des caméras)", list(zones), format_func=zones.get)
        sev = st.multiselect("Gravités", list(SEV), default=list(SEV), format_func=SEV.get)
        if st.form_submit_button("Ajouter", type="primary"):
            body = {"name": name.strip(), "level": level, "email": email.strip() or None, "camera_ids": cams,
                    "rule_ids": rules, "severities": sev}
            if tg.strip():
                try:
                    body["telegram_chat_id"] = int(tg.strip())
                except ValueError:
                    st.error("Identifiant Telegram : un nombre, donné par le bot après /start.")
                    st.stop()
            try:
                api.add_recipient(body)
                st.toast(f"{body['name']} ajouté")
                st.rerun()
            except ConsoleError as e:
                st.error(str(e))

st.subheader("Résumé quotidien")
st.caption("Chaque soir (18 h par défaut, DIGEST_TIME), un e-mail à chaque destinataire : alertes du jour de ses "
           "caméras, décisions, conformité par zone et alertes encore à traiter.")
if st.button("Envoyer le résumé du jour maintenant", icon=":material/mail:", disabled=not status["email"]):
    try:
        sent = api.digest()
        st.success(f"Résumé envoyé à {sum(n['ok'] for n in sent)} destinataire(s) sur {len(sent)}.")
    except ConsoleError as e:
        st.error(str(e))

st.subheader("Journal des envois")
try:
    log = api.notifications(limit=100)
except ConsoleError as e:
    st.warning(str(e))
    log = []
names = {r["id"]: r["name"] for r in recipients}
if log:
    st.dataframe([{"Quand": datetime.fromisoformat(n["at"]).astimezone().strftime("%d/%m %H:%M:%S"),
                   "Alerte": n["alert_id"] or "—", "Destinataire": names.get(n["recipient_id"], n["recipient_id"]),
                   "Canal": CHANNEL[n["channel"]], "Motif": EVENT[n["event"]],
                   "Résultat": "envoyé" if n["ok"] else f"échec : {n['detail']}"} for n in log], hide_index=True)
else:
    st.caption("Aucun envoi pour l'instant.")
