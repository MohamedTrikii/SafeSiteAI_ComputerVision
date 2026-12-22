"""notifier (#27): who gets which alert, Telegram decision buttons, e-mail, escalation, recipients API."""

import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient

import messages as msg
from channels import ChannelError
from main import AlertService, Service, create_app
from store import Store

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)
T = NOW.isoformat()


def alert(aid="al-1", status="new", camera="cam-1", rule="r-1", severity="warning", **kw):
    return {"id": aid, "camera_id": camera, "rule_id": rule, "kind": "missing_ppe", "severity": severity,
            "status": status, "missing": ["helmet"], "detail": "EPI manquant : casque · zone Levage",
            "confirmed_at": (NOW - timedelta(seconds=30)).isoformat(), "snapshot": f"/v1/alerts/{aid}/snapshot.jpg",
            "decision": None, **kw}


class FakeAlertService:
    """alert-service behind httpx.MockTransport."""

    def __init__(self):
        self.alerts = {}
        self.decisions = []
        self.queries = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if p == "/v1/alerts":
            self.queries.append(dict(req.url.params))
            status = req.url.params.get("status")
            return httpx.Response(200, json=[a for a in self.alerts.values() if status in (None, a["status"])])
        if p == "/v1/stats":
            return httpx.Response(200, json=[{"camera_id": "cam-1", "rule_id": "r-1", "day": "2026-12-22",
                                              "analyses": 100, "person_checks": 40, "violations": 4,
                                              "compliance_rate": 0.9}])
        if p == "/v1/cameras":
            return httpx.Response(200, json=[{"id": "cam-1", "name": "Grue nord", "site": "Chantier A"}])
        if p.endswith("/snapshot.jpg"):
            return httpx.Response(200, content=b"\xff\xd8jpeg")
        if p == "/v1/cameras/cam-1":
            return httpx.Response(200, json={"id": "cam-1", "name": "Grue nord", "site": "Chantier A"})
        if p == "/v1/cameras/cam-1/rules":
            return httpx.Response(200, json=[{"id": "r-1", "name": "Levage"}])
        if p.startswith("/v1/cameras/"):
            return httpx.Response(404, json={"detail": "unknown"})
        if p.endswith("/decision"):
            aid = p.split("/")[3]
            if self.alerts[aid]["decision"]:
                return httpx.Response(409, json={"detail": "already decided"})
            body = json.loads(req.content)
            self.decisions.append((aid, body))
            self.alerts[aid] = {**self.alerts[aid], "status": "confirmed", "decision": body}
            return httpx.Response(200, json=self.alerts[aid])
        if p.startswith("/v1/alerts/"):
            return httpx.Response(200, json=self.alerts[p.split("/")[3]])
        return httpx.Response(404)


class FakeTelegram:
    def __init__(self):
        self.sent, self.edits, self.answers, self.texts = [], [], [], []
        self.fail = False
        self.next_id = 100

    def send_photo(self, chat_id, photo, caption, keyboard):
        if self.fail:
            raise ChannelError("telegram sendPhoto: Forbidden: bot was blocked by the user")
        self.next_id += 1
        self.sent.append({"chat": chat_id, "photo": photo, "caption": caption, "keyboard": keyboard,
                          "id": self.next_id})
        return self.next_id

    def send_text(self, chat_id, text):
        self.texts.append((chat_id, text))

    def edit_keyboard(self, chat_id, message_id, keyboard):
        self.edits.append((chat_id, message_id, keyboard))

    def answer(self, callback_id, text):
        self.answers.append(text)


class FakeMailer:
    def __init__(self):
        self.sent = []

    def send(self, to, subject, body, image):
        self.sent.append({"to": to, "subject": subject, "body": body, "image": image})


@pytest.fixture
def ctx(tmp_path):
    fake = FakeAlertService()
    tg, mail = FakeTelegram(), FakeMailer()
    alerts = AlertService("http://alerts", httpx.Client(transport=httpx.MockTransport(fake)))
    svc = Service(Store(tmp_path / "n.db"), alerts, tg, mail, console_url="http://console:8501")
    with TestClient(create_app(svc, background=False)) as client:
        yield client, svc, fake, tg, mail


def add(client, **body):
    r = client.post("/v1/recipients", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def press(svc, chat, data, message_id=101):
    svc.handle({"update_id": 1, "callback_query": {"id": "cb", "data": data,
                                                   "message": {"message_id": message_id, "chat": {"id": chat}}}})


def test_message_text():
    cam, rule = {"name": "Grue nord", "site": "Chantier A"}, {"name": "Levage"}
    t = msg.text(alert(), cam, rule, "new", ZoneInfo("Africa/Tunis"))
    assert "🟠 Avertissement · EPI manquant : casque" in t
    assert "Caméra : Grue nord (Chantier A)" in t and "Zone : Levage" in t
    assert "Heure : 22/12/2026 09:59:30" in t                                   # site time (UTC+1)
    assert msg.text(alert(), cam, rule, "escalated", ZoneInfo("Africa/Tunis")).startswith("⏫ ESCALADE")
    assert "Détail" not in t                                                     # already said above
    near = alert(kind="vehicle_proximity", missing=[], detail="engin à 1,5 m (minimum 3 m) · zone Levage")
    assert "Détail : engin à 1,5 m" in msg.text(near, cam, rule, "new", ZoneInfo("Africa/Tunis"))
    assert msg.parse("a:verbal_reminder:al-1") == ("a", "verbal_reminder", "al-1")
    assert msg.parse("a:drop_table:al-1") is None and msg.parse("junk") is None
    for kind in ("ok", "no"):
        for row in msg.second_step(kind, "al-0123456789")["inline_keyboard"]:
            assert len(row[0]["callback_data"].encode()) <= 64                    # Telegram limit


def test_new_alert_to_level_1_once(ctx):
    client, svc, fake, tg, mail = ctx
    chef = add(client, name="Sami", telegram_chat_id=11, email="sami@chantier.tn")
    add(client, name="Leila HSE", level=2, telegram_chat_id=22)
    add(client, name="Autre chantier", telegram_chat_id=33, camera_ids=["cam-9"])
    add(client, name="Danger seulement", telegram_chat_id=44, severities=["danger"])
    fake.alerts["al-1"] = alert()
    sent = svc.poll(NOW)
    assert sorted((n.recipient_id, n.channel) for n in sent) == [(chef["id"], "email"), (chef["id"], "telegram")]
    assert [m["chat"] for m in tg.sent] == [11]
    assert tg.sent[0]["photo"] == b"\xff\xd8jpeg" and "Zone : Levage" in tg.sent[0]["caption"]
    assert tg.sent[0]["keyboard"] == msg.first_step("al-1")
    assert mail.sent[0]["image"] == b"\xff\xd8jpeg"
    assert "http://console:8501/?alert=al-1" in mail.sent[0]["body"]
    assert fake.queries[0]["since"] == (NOW - timedelta(hours=1)).isoformat()   # older alerts left alone
    assert svc.poll(NOW) == []                                                  # never twice


def test_escalation_goes_up_one_level(ctx):
    client, svc, fake, tg, _ = ctx
    add(client, name="Sami", telegram_chat_id=11)
    add(client, name="Leila HSE", level=2, telegram_chat_id=22)
    add(client, name="Directeur", level=3, telegram_chat_id=33)
    fake.alerts["al-1"] = alert(status="escalated")
    svc.poll(NOW)
    assert [m["chat"] for m in tg.sent] == [22]
    assert tg.sent[0]["caption"].startswith("⏫ ESCALADE")


def test_escalation_without_level_2_reminds_level_1(ctx):
    client, svc, fake, tg, _ = ctx
    add(client, name="Sami", telegram_chat_id=11)
    add(client, name="HSE autre site", level=2, telegram_chat_id=22, camera_ids=["cam-9"])
    fake.alerts["al-1"] = alert(status="escalated")
    svc.poll(NOW)
    assert [m["chat"] for m in tg.sent] == [11]


def test_failed_send_retried_then_given_up(ctx):
    client, svc, fake, tg, _ = ctx
    add(client, name="Sami", telegram_chat_id=11)
    fake.alerts["al-1"] = alert()
    tg.fail = True
    for _ in range(5):
        svc.poll(NOW)
    log = client.get("/v1/notifications", params={"alert_id": "al-1"}).json()
    assert len(log) == 3 and not any(n["ok"] for n in log) and "blocked" in log[0]["detail"]


def test_decision_from_telegram(ctx):
    client, svc, fake, tg, _ = ctx
    add(client, name="Sami", telegram_chat_id=11)
    add(client, name="Karim", telegram_chat_id=12)
    fake.alerts["al-1"] = alert()
    svc.poll(NOW)
    sami, karim = ({m["chat"]: m["id"] for m in tg.sent}[c] for c in (11, 12))    # message ids (order varies)
    press(svc, 11, "ok:al-1", sami)
    assert tg.edits[-1] == (11, sami, msg.second_step("ok", "al-1"))
    press(svc, 11, "back:al-1", sami)
    assert tg.edits[-1] == (11, sami, msg.first_step("al-1"))
    press(svc, 11, "a:verbal_reminder:al-1", sami)
    (aid, body), = fake.decisions
    assert aid == "al-1" and body["verdict"] == "true_violation" and body["action"] == "verbal_reminder"
    assert body["by"] == "Sami"
    assert tg.answers[-1] == "✅ Vraie infraction (Rappel oral) : décidé par Sami"
    assert {(c, m) for c, m, k in tg.edits if k is None} == {(11, sami), (12, karim)}   # buttons gone everywhere
    press(svc, 12, "r:ppe_worn:al-1", karim)                                      # too late
    assert tg.answers[-1] == "Déjà traitée : ✅ Vraie infraction (Rappel oral) : décidé par Sami"
    assert len(fake.decisions) == 1


def test_unknown_chat_cannot_decide(ctx):
    client, svc, fake, tg, _ = ctx
    fake.alerts["al-1"] = alert()
    press(svc, 999, "a:verbal_reminder:al-1")
    assert fake.decisions == [] and tg.answers[-1].startswith("Non autorisé")


def test_start_gives_the_chat_id(ctx):
    client, svc, _, tg, _ = ctx
    svc.handle({"update_id": 1, "message": {"text": "/start", "chat": {"id": 555}}})
    assert "555" in tg.texts[-1][1]
    add(client, name="Sami", telegram_chat_id=555)
    svc.handle({"update_id": 2, "message": {"text": "/start", "chat": {"id": 555}}})
    assert tg.texts[-1][1].startswith("Bonjour Sami")


def test_recipients_api(ctx):
    client, svc, _, tg, mail = ctx
    assert client.get("/health").json()["version"] == "0.5.0"
    assert client.post("/v1/recipients", json={"name": "Sans canal"}).status_code == 422
    assert client.post("/v1/recipients", json={"name": "X", "email": "pas-un-mail"}).status_code == 422
    r = add(client, name="Sami", email="sami@chantier.tn")
    assert client.patch(f"/v1/recipients/{r['id']}", json={"level": 2}).json()["level"] == 2
    assert client.patch(f"/v1/recipients/{r['id']}", json={"email": None}).status_code == 422   # no channel left
    assert client.patch(f"/v1/recipients/{r['id']}", json={"id": "x"}).status_code == 422
    test = client.post(f"/v1/recipients/{r['id']}/test").json()
    assert [(n["channel"], n["event"], n["ok"]) for n in test] == [("email", "test", True)]
    assert mail.sent[-1]["subject"] == "SafeSiteAI - message de test"
    svc.mailer = None
    assert client.post(f"/v1/recipients/{r['id']}/test").status_code == 409
    assert client.get("/v1/status").json()["email"] is False
    assert client.delete(f"/v1/recipients/{r['id']}").status_code == 204
    assert client.get(f"/v1/recipients/{r['id']}").status_code == 404


def test_daily_summary_once_after_digest_time(ctx):
    client, svc, fake, _, mail = ctx
    add(client, name="Sami", email="sami@chantier.tn")
    add(client, name="Autre chantier", email="autre@chantier.tn", camera_ids=["cam-9"])
    add(client, name="Telegram seul", telegram_chat_id=11)
    fake.alerts["al-1"] = alert(severity="danger", kind="forbidden_zone", missing=[],
                                detail="personne en zone interdite · zone Levage")
    fake.alerts["al-2"] = alert("al-2", status="rejected",
                                decision={"verdict": "false_alarm", "reason": "ppe_worn", "by": "Sami", "at": T})
    assert svc.digest(datetime(2026, 12, 22, 16, 0, tzinfo=timezone.utc)) == []            # 17:00 site time
    evening = datetime(2026, 12, 22, 17, 30, tzinfo=timezone.utc)                           # 18:30 site time
    sent = svc.digest(evening)
    assert [n.event for n in sent] == ["digest", "digest"] and all(n.ok for n in sent)
    by = {m["to"]: m for m in mail.sent}
    body = by["sami@chantier.tn"]["body"]
    assert by["sami@chantier.tn"]["subject"] == "SafeSiteAI - résumé du 22/12/2026 : 2 alerte(s), 1 à traiter"
    assert "Alertes : 2 (dont 1 danger)" in body and "0 vraies infractions, 1 fausses alertes" in body
    assert "Grue nord · Levage : 90 % (40 contrôles)" in body
    assert "personne en zone interdite · zone Levage (Grue nord, nouvelle)" in body
    assert "Alertes : 0" in by["autre@chantier.tn"]["body"]                                 # other cameras: nothing
    assert "Conformité" not in by["autre@chantier.tn"]["body"]
    assert svc.digest(evening + timedelta(hours=1)) == []                                   # once a day


def test_digest_on_demand(ctx):
    client, svc, _, _, mail = ctx
    add(client, name="Sami", email="sami@chantier.tn")
    assert [n["event"] for n in client.post("/v1/digest").json()] == ["digest"]
    assert mail.sent[-1]["subject"].startswith("SafeSiteAI - résumé du")
    svc.mailer = None
    assert client.post("/v1/digest").status_code == 409
