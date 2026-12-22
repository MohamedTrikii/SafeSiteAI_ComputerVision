"""notifier: tells the right people about each alert, on Telegram and by e-mail, and escalates (contract 0.5.0, #27).

Every NOTIFY_POLL_S seconds it reads the ``new`` and ``escalated`` alerts of alert-service:

* ``new`` -> level-1 recipients (site managers) whose cameras, zones and severities match;
* ``escalated`` (alert-service escalates a ``new`` alert nobody reacted to) -> the next level up that has a
  matching recipient (HSE manager), else level 1 again as a reminder.

Each alert goes once to each recipient, channel and event (failed sends retried up to NOTIFY_MAX_ATTEMPTS times).
Telegram: annotated photo + buttons "Vraie infraction" (then the action taken) / "Fausse alerte" (then the reason);
the decision goes to alert-service with the recipient's name, and the buttons disappear from every message about
that alert. E-mail: the photo attached and a link that opens the alert in the console.

Environment              Default                        Meaning
-----------------------  -----------------------------  -----------------------------------------------------------
ALERT_SERVICE_URL        http://localhost:8007          alert-service
NOTIFIER_DB              data/notifier.db               SQLite: recipients, delivery log
CONSOLE_URL              http://localhost:8501          link in the e-mails (the console's Alerts page)
TELEGRAM_BOT_TOKEN       (empty: Telegram off)          token from @BotFather: secret, .env only
SMTP_HOST / SMTP_PORT    (empty: e-mail off) / 587
SMTP_USER / SMTP_PASSWORD                               SMTP account: the password is a secret, .env only
SMTP_FROM                SMTP_USER                      sender address
SMTP_STARTTLS            1                              0 for a local relay without TLS
SITE_TZ                  Africa/Tunis                   time shown in the messages
NOTIFY_POLL_S            5                              how often alert-service is read
NOTIFY_MAX_AGE_S         3600                           older alerts are not notified (e.g. after a long stop)
NOTIFY_MAX_ATTEMPTS      3                              tries per recipient, channel and event
DIGEST_TIME              18:00                          daily e-mail summary, site time (empty = off)
"""

from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from fastapi import Body, FastAPI, HTTPException, Query, Response

import messages as msg
from channels import ChannelError, Mailer, Telegram
from shared.schemas import HealthResponse, Notification, Recipient, RecipientCreate
from store import Store, new_id

SERVICE_NAME = "notifier"
HERE = Path(__file__).resolve().parent
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)       # its INFO lines would print the bot token (URL)
log = logging.getLogger(SERVICE_NAME)


def env_float(name: str, default: float) -> float:
    v = os.getenv(name, "").strip()
    return float(v) if v else default


class AlertService:
    """The few alert-service routes the notifier uses."""

    def __init__(self, url: str, client: httpx.Client | None = None):
        self.url = url.rstrip("/")
        self.http = client or httpx.Client(timeout=10)

    def _get(self, path: str, **params):
        r = self.http.get(f"{self.url}{path}", params=params)
        r.raise_for_status()
        return r

    def alerts(self, status: str | None, since: datetime) -> list[dict]:
        params = {"since": since.isoformat(), "limit": 1000} | ({"status": status} if status else {})
        return self._get("/v1/alerts", **params).json()

    def stats(self, since: date) -> list[dict]:
        return self._get("/v1/stats", since=since.isoformat()).json()

    def cameras(self) -> list[dict]:
        return self._get("/v1/cameras").json()

    def alert(self, alert_id: str) -> dict:
        return self._get(f"/v1/alerts/{alert_id}").json()

    def camera(self, camera_id: str) -> dict | None:
        try:
            return self._get(f"/v1/cameras/{camera_id}").json()
        except httpx.HTTPStatusError:
            return None

    def rules(self, camera_id: str) -> list[dict]:
        try:
            return self._get(f"/v1/cameras/{camera_id}/rules").json()
        except httpx.HTTPStatusError:
            return []

    def rule(self, camera_id: str, rule_id: str) -> dict | None:
        return next((r for r in self.rules(camera_id) if r["id"] == rule_id), None)

    def image(self, path: str | None) -> bytes | None:
        if not path:
            return None
        try:
            return self._get(path).content
        except httpx.HTTPStatusError:
            return None

    def decide(self, alert_id: str, body: dict) -> httpx.Response:
        return self.http.post(f"{self.url}/v1/alerts/{alert_id}/decision", json=body)


class Service:
    def __init__(self, store: Store, alerts: AlertService, telegram: Telegram | None, mailer: Mailer | None,
                 console_url: str = "http://localhost:8501", tz: str = "Africa/Tunis", max_age_s: float = 3600,
                 max_attempts: int = 3, digest_at: time | None = time(18, 0)):
        self.store, self.alerts, self.telegram, self.mailer = store, alerts, telegram, mailer
        self.console_url, self.tz = console_url.rstrip("/"), ZoneInfo(tz)
        self.max_age, self.max_attempts = timedelta(seconds=max_age_s), max_attempts
        self.digest_at = digest_at
        self.last_poll: datetime | None = None
        self.last_error = ""

    @classmethod
    def from_env(cls) -> "Service":
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        host = os.getenv("SMTP_HOST", "").strip()
        user = os.getenv("SMTP_USER", "").strip()
        mailer = Mailer(host, int(env_float("SMTP_PORT", 587)), user, os.getenv("SMTP_PASSWORD", ""),
                        os.getenv("SMTP_FROM", "").strip() or user,
                        starttls=os.getenv("SMTP_STARTTLS", "1") != "0") if host else None
        return cls(Store(os.getenv("NOTIFIER_DB", str(HERE / "data" / "notifier.db"))),
                   AlertService(os.getenv("ALERT_SERVICE_URL", "http://localhost:8007")),
                   Telegram(token) if token else None, mailer,
                   console_url=os.getenv("CONSOLE_URL", "http://localhost:8501"),
                   tz=os.getenv("SITE_TZ", "Africa/Tunis"), max_age_s=env_float("NOTIFY_MAX_AGE_S", 3600),
                   max_attempts=int(env_float("NOTIFY_MAX_ATTEMPTS", 3)),
                   digest_at=time.fromisoformat(d) if (d := os.getenv("DIGEST_TIME", "18:00").strip()) else None)

    def channels(self, r: Recipient) -> list[str]:
        out = []
        if r.telegram_chat_id is not None and self.telegram:
            out.append("telegram")
        if r.email and self.mailer:
            out.append("email")
        return out

    # sending -------------------------------------------------------------------------------------------------
    def poll(self, now: datetime | None = None) -> list[Notification]:
        """Notify the new and escalated alerts not sent yet. Returns what was sent (or attempted)."""
        now = now or datetime.now(timezone.utc)
        recipients = [r.model_dump() for r in self.store.recipients()]
        done = []
        for event in ("new", "escalated"):
            for alert in self.alerts.alerts(event, now - self.max_age):
                levels = msg.levels_for(event, recipients, alert)
                ctx = None
                for rd in recipients:
                    if not msg.matches(rd, alert, event, levels):
                        continue
                    r = Recipient.model_validate(rd)
                    for ch in self.channels(r):
                        if (self.store.was_sent(alert["id"], r.id, ch, event)
                                or self.store.attempts(alert["id"], r.id, ch, event) >= self.max_attempts):
                            continue
                        ctx = ctx or self._context(alert)
                        done.append(self._send(alert, r, ch, event, ctx, now))
        self.last_poll = now
        return done

    def _context(self, alert: dict) -> dict:
        return {"camera": self.alerts.camera(alert["camera_id"]),
                "rule": self.alerts.rule(alert["camera_id"], alert["rule_id"]),
                "photo": self.alerts.image(alert.get("snapshot"))}

    def link(self, alert_id: str) -> str:
        return f"{self.console_url}/?alert={alert_id}"

    def _send(self, alert: dict, r: Recipient, channel: str, event: str, ctx: dict, now: datetime) -> Notification:
        body = msg.text(alert, ctx["camera"], ctx["rule"], event, self.tz,
                        link=self.link(alert["id"]) if channel == "email" else "")
        chat_id = message_id = None
        try:
            if channel == "telegram":
                chat_id = r.telegram_chat_id
                message_id = self.telegram.send_photo(chat_id, ctx["photo"], body, msg.first_step(alert["id"]))
            else:
                self.mailer.send(r.email, msg.subject(alert, ctx["camera"], event), body, ctx["photo"])
            n = Notification(alert_id=alert["id"], recipient_id=r.id, channel=channel, event=event, at=now, ok=True)
            log.info("alert %s (%s) sent to %s by %s", alert["id"], event, r.name, channel)
        except ChannelError as e:
            n = Notification(alert_id=alert["id"], recipient_id=r.id, channel=channel, event=event, at=now, ok=False,
                             detail=str(e))
            log.warning("alert %s (%s) to %s by %s failed: %s", alert["id"], event, r.name, channel, e)
        self.store.log(n, chat_id, message_id)
        return n

    def test(self, r: Recipient) -> list[Notification]:
        """Send a test message on each of the recipient's channels."""
        now = datetime.now(timezone.utc)
        text = f"SafeSiteAI : message de test pour {r.name} (niveau {r.level}). Les alertes arriveront ici."
        out = []
        for ch in self.channels(r):
            try:
                if ch == "telegram":
                    self.telegram.send_text(r.telegram_chat_id, text)
                else:
                    self.mailer.send(r.email, "SafeSiteAI - message de test", text, None)
                n = Notification(alert_id=None, recipient_id=r.id, channel=ch, event="test", at=now, ok=True)
            except ChannelError as e:
                n = Notification(alert_id=None, recipient_id=r.id, channel=ch, event="test", at=now, ok=False,
                                 detail=str(e))
            self.store.log(n)
            out.append(n)
        return out

    # daily summary -------------------------------------------------------------------------------------------
    def digest(self, now: datetime | None = None, force: bool = False) -> list[Notification]:
        """E-mail summary of the day to every recipient with an e-mail, once a day after DIGEST_TIME (site time).
        force: send now (console button, tests), without marking the day as done."""
        now = now or datetime.now(timezone.utc)
        local = now.astimezone(self.tz)
        day = local.date()
        due = self.digest_at is not None and local.time() >= self.digest_at and \
            self.store.get("digest_day") != day.isoformat()
        if self.mailer is None or not (force or due):
            return []
        alerts = self.alerts.alerts(None, datetime.combine(day, time(0), self.tz))
        stats = [s for s in self.alerts.stats(day) if s["day"] == day.isoformat()]
        cameras = {c["id"]: c["name"] for c in self.alerts.cameras()}
        rules = {r["id"]: r["name"] for cid in {s["camera_id"] for s in stats} for r in self.alerts.rules(cid)}
        out = []
        for r in self.store.recipients():
            if not (r.enabled and r.email):
                continue
            rd = r.model_dump()
            mine = [a for a in alerts if msg.concerns(rd, a)]
            zones = [s for s in stats if (not r.camera_ids or s["camera_id"] in r.camera_ids)
                     and (not r.rule_ids or s["rule_id"] in r.rule_ids)]
            subject, body = msg.digest(day, mine, zones, cameras, rules, f"{self.console_url}/")
            try:
                self.mailer.send(r.email, subject, body, None)
                n = Notification(alert_id=None, recipient_id=r.id, channel="email", event="digest", at=now, ok=True)
            except ChannelError as e:
                n = Notification(alert_id=None, recipient_id=r.id, channel="email", event="digest", at=now, ok=False,
                                 detail=str(e))
            self.store.log(n)
            out.append(n)
        if due and not force:
            self.store.set("digest_day", day.isoformat())
            log.info("daily summary sent to %d recipients", len(out))
        return out

    # Telegram updates ----------------------------------------------------------------------------------------
    def handle(self, update: dict) -> None:
        if "callback_query" in update:
            self._button(update["callback_query"])
        elif (m := update.get("message")) and m.get("text", "").startswith("/start"):
            chat = m["chat"]["id"]
            known = self.store.by_chat(chat)
            self.telegram.send_text(chat, f"Bonjour {known.name} : vous recevez les alertes SafeSiteAI ici." if known
                                    else f"Votre identifiant Telegram SafeSiteAI : {chat}\nDonnez-le au responsable "
                                         "HSE : il l'ajoute dans la console (page Notifications).")

    def _button(self, cq: dict) -> None:
        chat, message_id = cq["message"]["chat"]["id"], cq["message"]["message_id"]
        who = self.store.by_chat(chat)
        parsed = msg.parse(cq.get("data", ""))
        if who is None or parsed is None:
            self.telegram.answer(cq["id"], "Non autorisé : ce compte n'est pas un destinataire SafeSiteAI.")
            return
        step, code, alert_id = parsed
        if step in ("ok", "no"):
            self.telegram.edit_keyboard(chat, message_id, msg.second_step(step, alert_id))
            self.telegram.answer(cq["id"], "Quelle action ?" if step == "ok" else "Pourquoi ?")
            return
        if step == "back":
            self.telegram.edit_keyboard(chat, message_id, msg.first_step(alert_id))
            self.telegram.answer(cq["id"], "")
            return
        r = self.alerts.decide(alert_id, msg.decision(step, code, who.name, datetime.now(timezone.utc)))
        if r.status_code == 200:
            text = msg.outcome(step, code, who.name)
            log.info("alert %s decided from Telegram by %s", alert_id, who.name)
        else:
            a = self.alerts.alert(alert_id) if r.status_code == 409 else None
            if a is None or not a.get("decision"):
                self.telegram.answer(cq["id"], f"Échec : alert-service a répondu {r.status_code}.")
                return
            d = a["decision"]
            text = "Déjà traitée : " + msg.outcome("a" if d["verdict"] == "true_violation" else "r",
                                                   d.get("action") or d.get("reason"), d["by"])
        self.telegram.answer(cq["id"], text)
        for c, m_id in set(self.store.messages(alert_id)) | {(chat, message_id)}:
            try:
                self.telegram.edit_keyboard(c, m_id, None)
                self.telegram.send_text(c, text)
            except ChannelError:               # message deleted by the user: nothing to update
                pass

    def telegram_loop(self, stop: threading.Event) -> None:
        offset = int(self.store.get("telegram_offset", "0"))
        while not stop.is_set():
            try:
                for u in self.telegram.updates(offset):
                    offset = u["update_id"] + 1
                    self.store.set("telegram_offset", str(offset))
                    self.handle(u)
            except Exception as e:                 # network down, Telegram error: retry, keep the thread alive
                self.last_error = f"telegram: {e}"
                log.warning("telegram updates: %s", e)
                stop.wait(5)

    def poll_loop(self, stop: threading.Event, every_s: float) -> None:
        while not stop.wait(every_s):
            try:
                self.poll()
                self.digest()
                self.last_error = ""
            except Exception as e:                 # alert-service down: retry at the next round
                self.last_error = f"alert-service: {type(e).__name__}: {e}"
                log.warning("poll failed: %s", self.last_error)


def create_app(service: Service | None = None, background: bool = True) -> FastAPI:
    svc = service or Service.from_env()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop = threading.Event()
        if background:
            threading.Thread(target=svc.poll_loop, args=(stop, env_float("NOTIFY_POLL_S", 5)), daemon=True).start()
            if svc.telegram:
                threading.Thread(target=svc.telegram_loop, args=(stop,), daemon=True).start()
        log.info("ready: telegram %s, e-mail %s", "on" if svc.telegram else "off", "on" if svc.mailer else "off")
        yield
        stop.set()

    app = FastAPI(title="SafeSiteAI notifier", version="0.5.0", lifespan=lifespan)
    app.state.service = svc

    def get(rid: str) -> Recipient:
        r = svc.store.recipient(rid)
        if r is None:
            raise HTTPException(404, f"unknown recipient {rid}")
        return r

    @app.get("/health", response_model=HealthResponse)
    def health():
        return HealthResponse(service=SERVICE_NAME)

    @app.get("/v1/status")
    def status():
        return {"telegram": svc.telegram is not None, "email": svc.mailer is not None,
                "last_poll": svc.last_poll.isoformat() if svc.last_poll else None, "last_error": svc.last_error}

    @app.get("/v1/recipients", response_model=list[Recipient])
    def list_recipients():
        return svc.store.recipients()

    @app.post("/v1/recipients", response_model=Recipient, status_code=201)
    def add_recipient(body: RecipientCreate):
        return svc.store.put(Recipient(id=new_id(), **body.model_dump()))

    @app.get("/v1/recipients/{rid}", response_model=Recipient)
    def read_recipient(rid: str):
        return get(rid)

    @app.patch("/v1/recipients/{rid}", response_model=Recipient)
    def edit_recipient(rid: str, patch: dict = Body(...)):
        r = get(rid)
        unknown = set(patch) - set(RecipientCreate.model_fields)
        if unknown:
            raise HTTPException(422, f"unknown fields: {sorted(unknown)}")
        try:
            return svc.store.put(Recipient.model_validate({**r.model_dump(), **patch}))
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @app.delete("/v1/recipients/{rid}", status_code=204)
    def remove_recipient(rid: str):
        get(rid)
        svc.store.delete(rid)
        return Response(status_code=204)

    @app.post("/v1/recipients/{rid}/test", response_model=list[Notification])
    def test_recipient(rid: str):
        r = get(rid)
        if not svc.channels(r):
            raise HTTPException(409, "no channel available: set TELEGRAM_BOT_TOKEN / SMTP_HOST on the notifier, "
                                     "and a Telegram id or an e-mail on the recipient")
        return svc.test(r)

    @app.post("/v1/digest", response_model=list[Notification])
    def send_digest():
        """Send today's summary now to every recipient with an e-mail (the evening one is still sent)."""
        if svc.mailer is None:
            raise HTTPException(409, "e-mail off: set SMTP_HOST on the notifier")
        return svc.digest(force=True)

    @app.get("/v1/notifications", response_model=list[Notification])
    def notifications(alert_id: str | None = None, since: datetime | None = None,
                      limit: int = Query(200, ge=1, le=2000)):
        if since is not None and since.tzinfo is None:
            raise HTTPException(422, "since: give a time zone, e.g. 2026-12-21T09:00:00+01:00")
        return svc.store.log_entries(alert_id, since, limit)

    return app


app = create_app() if os.getenv("NOTIFIER_NO_APP") != "1" else None
