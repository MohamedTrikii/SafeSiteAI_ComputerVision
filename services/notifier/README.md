# notifier (HSE console, #27)

Tells the right people about each alert, where they are: **Telegram** (annotated photo + decision buttons) and
**e-mail** (photo attached + link to the console). The console itself is the third channel: the Alerts page shows a
toast and refreshes its queue when a new alert arrives. WhatsApp / SMS need a paid provider: V2.

Contract 0.5.0: models `Recipient`, `Notification` in [`shared/schemas.py`](../../shared/schemas.py), routes in
[`docs/api-contracts.md`](../../docs/api-contracts.md#notifier-8008-hse-console). Port **8008**.

CRISP-DM phase 6, deployment (planning the deployment): [report, section 2.11](../../docs/report/02-ppe-module.md).

## Who receives what

| Event (alert-service) | Recipients |
|---|---|
| `new` (confirmed on 3 of 5 analyses) | level 1 (site managers) whose cameras, zones and severities match |
| `escalated` (no reaction in 120 s for danger, 300 s for a warning) | the next level up with a matching recipient (2 = HSE manager, then 3), else level 1 again |

Every evening (`DIGEST_TIME`, 18:00 site time) each recipient with an e-mail also receives the **daily summary**:
the day's alerts of their cameras and zones, decisions and field precision, compliance per zone, alerts still to
handle (button "Envoyer le résumé du jour maintenant" in the console, or `POST /v1/digest`).

Each alert is sent once per recipient, channel and event; a failed send is retried at the next rounds, up to
`NOTIFY_MAX_ATTEMPTS`. Every attempt is in the delivery log (`GET /v1/notifications`, console page Notifications).
Alerts older than `NOTIFY_MAX_AGE_S` are not sent (no flood after a long stop).

## Deciding from Telegram

1. The message: annotated photo, severity, missing items, camera, site, zone, time, detail.
2. **✅ Vraie infraction** → the action taken (rappel oral, arrêt de la tâche, EPI fourni, formation, autre);
   **❌ Fausse alerte** → the reason (EPI bien porté, pas une personne, hors zone, image floue, autre); **↩ Retour**.
3. The decision goes to alert-service with the recipient's name: it counts in the indicators, appears in the
   audit trail ("décidé depuis Telegram"), and a false alarm "EPI bien porté" becomes retraining data (P15).
4. The buttons disappear from every message about this alert; a late click answers "Déjà traitée : … par …".

Only chats registered as a recipient can decide.

## Setup

**Telegram bot** (free): in Telegram, talk to `@BotFather`, `/newbot`, keep the token. Each person sends `/start` to
the bot: it answers with their Telegram id, which the HSE manager enters in the console (page Notifications). The
notifier uses long polling: the site server needs no public address or open port.

**E-mail**: any SMTP account (company server, or Gmail with an app password), port 587 with STARTTLS.

**Secrets**: in the git-ignored `.env` at the repo root only, never in the code, the database or a commit:

```bash
TELEGRAM_BOT_TOKEN=123456:ABC...
SMTP_HOST=smtp.entreprise.tn
SMTP_USER=alertes@entreprise.tn
SMTP_PASSWORD=...
CONSOLE_URL=http://192.168.1.20:8501     # the console as the recipients reach it (link in the e-mails)
```

Empty token or host = that channel is off (the console shows it). The bot token never appears in the logs (HTTP
client logs are silenced, errors keep only the error type).

| Variable | Default | Meaning |
|---|---|---|
| `ALERT_SERVICE_URL` | `http://localhost:8007` | alert-service |
| `NOTIFIER_DB` | `data/notifier.db` (`/app/data/notifier.db` in Docker) | recipients, delivery log |
| `CONSOLE_URL` | `http://localhost:8501` | link in the e-mails |
| `TELEGRAM_BOT_TOKEN` | (empty: off) | secret |
| `SMTP_HOST` / `SMTP_PORT` | (empty: off) / 587 | |
| `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | | password: secret; `SMTP_FROM` defaults to `SMTP_USER` |
| `SMTP_STARTTLS` | 1 | 0 for a local relay without TLS |
| `SITE_TZ` | `Africa/Tunis` | time shown in the messages |
| `NOTIFY_POLL_S` / `NOTIFY_MAX_AGE_S` / `NOTIFY_MAX_ATTEMPTS` | 5 / 3600 / 3 | |
| `DIGEST_TIME` | 18:00 | daily e-mail summary, site time (empty = off) |

## Run and test

```bash
cd services/notifier
pip install -r requirements-dev.txt
py -m pytest -q                                            # routing, escalation, Telegram buttons, summary, API
PYTHONPATH=../.. uvicorn main:app --port 8008
```

With Docker: `docker compose up notifier` (data kept in `services/notifier/data/`, git-ignored). The tests use fake
channels: nothing is sent to Telegram or by e-mail.
