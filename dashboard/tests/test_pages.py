"""The 4 console pages run end to end against a fake alert-service (Streamlit AppTest)."""

import io

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

import common

T = "2026-12-21T09:00:00+00:00"
ALERT = {"id": "al-1", "camera_id": "c1", "rule_id": "r1", "kind": "missing_ppe", "severity": "warning",
         "status": "new", "person_track_id": 7, "missing": ["helmet"], "detail": "EPI manquant : casque · zone Levage",
         "first_seen": T, "confirmed_at": T, "last_seen": T, "snapshot": "/s.jpg", "crop": "/c.jpg", "decision": None}
CAM = {"id": "c1", "name": "Grue nord", "url": "rtsp://***@10.0.0.5/s", "site": "Chantier A", "location": None,
       "enabled": True, "analysis_interval_s": 3.0, "status": "online", "last_frame_at": T}
RULE = {"id": "r1", "camera_id": "c1", "name": "Levage", "polygon": [[0, 0], [100, 0], [100, 100]],
        "required_ppe": ["helmet"], "forbidden": False, "max_persons": None, "min_vehicle_distance_m": None,
        "active_hours": None, "enabled": True}


def jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (320, 240)).save(buf, "JPEG")
    return buf.getvalue()


class FakeConsole:
    def __init__(self):
        self.decisions = []

    def alerts(self, **kw):
        return [dict(ALERT)]

    def cameras(self):
        return [dict(CAM)]

    def rules(self, camera_id):
        return [dict(RULE)]

    def evidence(self, path):
        return jpeg()

    def frame(self, camera_id):
        return jpeg()

    def history(self, alert_id):
        return [{"at": T, "from_status": None, "to_status": "new", "by": "alert-service", "note": ""}]

    def decide(self, alert_id, d):
        self.decisions.append(d)
        return {**ALERT, "status": "confirmed"}

    def stats(self, since=None):
        return [{"camera_id": "c1", "rule_id": "r1", "day": "2026-12-21", "analyses": 4, "person_checks": 4,
                 "violations": 3, "compliance_rate": 0.25}]

    def worker_status(self):
        return {"cameras": {"c1": {"analyses": 12, "alerts": 1, "last_error": None}}}

    # notifier
    recipients_ = None

    def notifier_status(self):
        return {"telegram": True, "email": False, "last_poll": T, "last_error": ""}

    def recipients(self):
        if self.recipients_ is None:
            self.recipients_ = [{"id": "rc-1", "name": "Sami", "level": 1, "telegram_chat_id": 11, "email": None,
                                 "camera_ids": [], "rule_ids": [], "severities": ["danger", "warning"],
                                 "enabled": True}]
        return self.recipients_

    def add_recipient(self, body):
        self.recipients().append({"id": "rc-2", "telegram_chat_id": None, "enabled": True, **body})
        return self.recipients_[-1]

    def test_recipient(self, rid):
        return [{"alert_id": None, "recipient_id": rid, "channel": "telegram", "event": "test", "at": T, "ok": True,
                 "detail": ""}]

    def digest(self):
        return [{"alert_id": None, "recipient_id": "rc-1", "channel": "email", "event": "digest", "at": T,
                 "ok": True, "detail": ""}]

    def notifications(self, limit=100):
        return [{"alert_id": "al-1", "recipient_id": "rc-1", "channel": "telegram", "event": "new", "at": T,
                 "ok": True, "detail": ""}]


@pytest.fixture
def fake(monkeypatch):
    f = FakeConsole()
    monkeypatch.setattr(common, "console", lambda: f)
    return f


def run(page, **query):
    at = AppTest.from_file("app.py", default_timeout=30)
    at.query_params.update(query)
    at.run()
    if page:
        at.switch_page(page).run()
    assert not at.exception, at.exception
    return at


def test_alerts_page_and_decision(fake):
    at = run(None)                                         # default page: Alertes
    assert at.title[0].value == "Alertes"
    assert any("EPI manquant : casque · zone Levage" in o for o in at.selectbox[0].options)
    at.text_input(key="user_name").set_value("chef.chantier")
    at.button[-1].click().run()                            # "Enregistrer la décision" (Vraie infraction, 1st action)
    assert not at.exception, at.exception
    [d] = fake.decisions
    assert (d["verdict"], d["action"], d["by"]) == ("true_violation", "verbal_reminder", "chef.chantier")


def test_cameras_page(fake):
    at = run("views/cameras.py")
    assert at.title[0].value == "Caméras et zones"
    assert any("Levage" in m.value for m in at.markdown)


def test_indicators_page(fake):
    at = run("views/indicateurs.py")
    assert [m.label for m in at.metric][:2] == ["Conformité", "Précision terrain"]
    assert at.metric[0].value == "25.0 %"


def test_sources_page_connected_cameras(fake):
    at = run("views/sources.py")
    at.radio[0].set_value("Caméras connectées").run()
    assert not at.exception, at.exception
    assert at.dataframe[0].value.iloc[0]["Analyses"] == 12


def test_alert_link_from_an_email(fake):
    at = run(None, alert="al-404")
    assert "al-404" in at.info[0].value                    # decided meanwhile: said, not an error
    at = run(None, alert="al-1")
    assert not at.info


def test_notifications_page(fake):
    at = run("views/notifications.py")
    assert at.title[0].value == "Notifications"
    assert at.dataframe[0].value.iloc[0]["Nom"] == "Sami"
    assert at.dataframe[1].value.iloc[0]["Résultat"] == "envoyé"
    at.button[0].click().run()                             # message de test
    assert "Telegram : envoyé" in at.success[0].value
    form = {t.label: t for t in at.text_input}
    form["Nom"].set_value("Leila")
    form["E-mail"].set_value("leila@entreprise.tn")
    at.selectbox[1].set_value(2)                           # Niveau
    next(b for b in at.button if b.label == "Ajouter").click().run()
    assert not at.exception, at.exception
    added = fake.recipients_[-1]
    assert (added["name"], added["level"], added["email"]) == ("Leila", 2, "leila@entreprise.tn")


def test_daily_summary_button(fake, monkeypatch):
    monkeypatch.setattr(FakeConsole, "notifier_status",
                        lambda self: {"telegram": False, "email": True, "last_poll": T, "last_error": ""})
    at = run("views/notifications.py")
    next(b for b in at.button if b.label == "Envoyer le résumé du jour maintenant").click().run()
    assert not at.exception, at.exception
    assert "Résumé envoyé à 1 destinataire(s) sur 1." in [m.value for m in at.success]


class FakePPE:
    def __init__(self):
        self.calls = 0

    def detect(self, img, filename="image.jpg"):
        self.calls += 1
        return {"image_id": "y", "processing_ms": 3000, "ppe": [{"person_id": 1, "status": "non_compliant",
                "missing": ["helmet"], "not_seen": [], "detections": [
                    {"label": "No-PPE", "item": "helmet", "box": [10, 10, 60, 60], "score": 0.99}]}]}


def test_ppe_test_page(fake, monkeypatch):
    ppe = FakePPE()
    monkeypatch.setattr(common, "ppe_service", lambda: ppe)
    at = run("views/ppe_test.py")
    assert at.title[0].value == "Test PPE"
    assert not at.button                                    # no image yet: no button
    at.radio[0].set_value("Photo webcam").run()
    assert not at.exception, at.exception


def test_sources_page_says_results_are_simulated(fake):
    at = run("views/sources.py")
    assert "Résultats simulés" in at.warning[0].value
    assert at.toggle[0].value is False


def test_page_explains_a_stopped_service(fake, monkeypatch):
    from console_client import Unreachable

    def down(self, **kw):
        raise Unreachable("Alertes : service injoignable (http://localhost:8007).")
    monkeypatch.setattr(FakeConsole, "alerts", down)
    at = run(None)
    assert not at.error                                      # an explanation, not a red error
    assert any("console complète" in m.value for m in at.markdown)
