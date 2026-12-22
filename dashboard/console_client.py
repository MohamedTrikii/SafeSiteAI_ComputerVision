"""Client of alert-service (cameras, zone rules, alerts, decisions, statistics), camera-worker (status, frames) and
notifier (recipients, delivery log).

Every error becomes a ConsoleError with a message the HSE manager can read.
"""

from __future__ import annotations

from datetime import date

import requests


class ConsoleError(Exception):
    """Readable message for the console."""


class Unreachable(ConsoleError):
    """The service does not answer at all (not started, e.g. light mode)."""


class Console:
    def __init__(self, alert_url: str, worker_url: str, notifier_url: str = "http://localhost:8008",
                 timeout_s: float = 10) -> None:
        self.alert_url, self.worker_url = alert_url.rstrip("/"), worker_url.rstrip("/")
        self.notifier_url = notifier_url.rstrip("/")
        self.timeout_s = timeout_s
        self.http = requests.Session()

    def _call(self, method: str, url: str, what: str, **kw):
        try:
            r = self.http.request(method, url, timeout=self.timeout_s, **kw)
        except requests.ConnectionError as e:
            raise Unreachable(f"{what} : service injoignable ({url.split('/v1')[0]}). "
                               "Console complète : start.bat docker. En mode léger (start.bat), seule la page "
                               "Test PPE fonctionne.") from e
        except requests.Timeout as e:
            raise ConsoleError(f"{what} : pas de réponse en {self.timeout_s:.0f} s.") from e
        if not r.ok:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            raise ConsoleError(f"{what} : refusé (HTTP {r.status_code}) : {detail}")
        return r

    def _json(self, method: str, path: str, what: str, **kw):
        r = self._call(method, f"{self.alert_url}{path}", what, **kw)
        return None if r.status_code == 204 else r.json()

    # cameras and rules
    def cameras(self) -> list[dict]:
        return self._json("GET", "/v1/cameras", "Liste des caméras")

    def add_camera(self, body: dict) -> dict:
        return self._json("POST", "/v1/cameras", "Ajout de la caméra", json=body)

    def edit_camera(self, camera_id: str, patch: dict) -> dict:
        return self._json("PATCH", f"/v1/cameras/{camera_id}", "Modification de la caméra", json=patch)

    def delete_camera(self, camera_id: str) -> None:
        self._json("DELETE", f"/v1/cameras/{camera_id}", "Suppression de la caméra")

    def rules(self, camera_id: str) -> list[dict]:
        return self._json("GET", f"/v1/cameras/{camera_id}/rules", "Zones de la caméra")

    def add_rule(self, camera_id: str, body: dict) -> dict:
        return self._json("POST", f"/v1/cameras/{camera_id}/rules", "Ajout de la zone", json=body)

    def edit_rule(self, rule_id: str, patch: dict) -> dict:
        return self._json("PATCH", f"/v1/rules/{rule_id}", "Modification de la zone", json=patch)

    def delete_rule(self, rule_id: str) -> None:
        self._json("DELETE", f"/v1/rules/{rule_id}", "Suppression de la zone")

    # alerts
    def alerts(self, **filters) -> list[dict]:
        params = {k: v for k, v in filters.items() if v is not None}
        return self._json("GET", "/v1/alerts", "File des alertes", params=params)

    def seen(self, alert_id: str, by: str) -> dict:
        return self._json("POST", f"/v1/alerts/{alert_id}/seen", "Alerte vue", params={"by": by})

    def decide(self, alert_id: str, decision: dict) -> dict:
        return self._json("POST", f"/v1/alerts/{alert_id}/decision", "Décision", json=decision)

    def close(self, alert_id: str, by: str) -> dict:
        return self._json("POST", f"/v1/alerts/{alert_id}/close", "Clôture", params={"by": by})

    def history(self, alert_id: str) -> list[dict]:
        return self._json("GET", f"/v1/alerts/{alert_id}/history", "Historique de l'alerte")

    def evidence(self, path: str) -> bytes:
        return self._call("GET", f"{self.alert_url}{path}", "Image de l'alerte").content

    def stats(self, since: date | None = None) -> list[dict]:
        return self._json("GET", "/v1/stats", "Statistiques", params={"since": since.isoformat()} if since else {})

    # camera-worker
    def worker_status(self) -> dict:
        return self._call("GET", f"{self.worker_url}/v1/status", "État de l'analyse continue").json()

    def frame(self, camera_id: str) -> bytes:
        return self._call("GET", f"{self.worker_url}/v1/cameras/{camera_id}/frame.jpg", "Image de la caméra").content

    # notifier
    def _notifier(self, method: str, path: str, what: str, **kw):
        r = self._call(method, f"{self.notifier_url}{path}", what, **kw)
        return None if r.status_code == 204 else r.json()

    def notifier_status(self) -> dict:
        return self._notifier("GET", "/v1/status", "État des notifications")

    def recipients(self) -> list[dict]:
        return self._notifier("GET", "/v1/recipients", "Destinataires")

    def add_recipient(self, body: dict) -> dict:
        return self._notifier("POST", "/v1/recipients", "Ajout du destinataire", json=body)

    def edit_recipient(self, rid: str, patch: dict) -> dict:
        return self._notifier("PATCH", f"/v1/recipients/{rid}", "Modification du destinataire", json=patch)

    def delete_recipient(self, rid: str) -> None:
        self._notifier("DELETE", f"/v1/recipients/{rid}", "Suppression du destinataire")

    def test_recipient(self, rid: str) -> list[dict]:
        return self._notifier("POST", f"/v1/recipients/{rid}/test", "Message de test")

    def digest(self) -> list[dict]:
        return self._notifier("POST", "/v1/digest", "Résumé du jour")

    def notifications(self, limit: int = 100) -> list[dict]:
        return self._notifier("GET", "/v1/notifications", "Journal des envois", params={"limit": limit})
