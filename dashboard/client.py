"""Orchestrator client with readable errors."""

import io
import json

import requests
from PIL import Image


class AnalyzeError(Exception):
    """Readable message for the dashboard."""


class Orchestrator:
    def __init__(self, url: str, timeout_s: float = 60) -> None:
        self.url = url.rstrip("/")
        self.timeout_s = timeout_s
        self.session = requests.Session()

    def analyze(self, img: Image.Image, filename: str = "frame.jpg") -> dict:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        try:
            r = self.session.post(
                f"{self.url}/v1/analyze",
                files={"image": (filename, buf.getvalue(), "image/jpeg")},
                timeout=self.timeout_s,
            )
        except requests.ConnectionError as e:
            raise AnalyzeError(f"Orchestrateur injoignable ({self.url}) : la stack est-elle lancée (start.bat docker) ?") from e
        except requests.Timeout as e:
            raise AnalyzeError(f"L'orchestrateur n'a pas répondu en {self.timeout_s:.0f} s.") from e
        if not r.ok:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            raise AnalyzeError(f"Échec de l'analyse (HTTP {r.status_code}) : {detail}")
        return r.json()

    def zones(self) -> list[dict] | None:
        """Zone polygons, or None if they cannot be loaded."""
        try:
            return self.session.get(f"{self.url}/v1/zones", timeout=10).json()
        except (requests.RequestException, ValueError):
            return None


class PPEService:
    """ppe-service called directly (page Test PPE): the real PPE model, without the person detector."""

    def __init__(self, url: str, timeout_s: float = 120) -> None:
        self.url = url.rstrip("/")
        self.timeout_s = timeout_s
        self.session = requests.Session()

    def detect(self, img: Image.Image, filename: str = "image.jpg") -> dict:
        """PPEDetectResponse for one 'person' covering the whole image: every box the model keeps comes back."""
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        whole = [{"id": 1, "box": [0, 0, img.width, img.height], "score": 1.0}]
        try:
            r = self.session.post(f"{self.url}/v1/ppe/detect",
                                  files={"image": (filename, buf.getvalue(), "image/jpeg")},
                                  data={"persons": json.dumps(whole)}, timeout=self.timeout_s)
        except requests.ConnectionError as e:
            raise AnalyzeError(f"ppe-service injoignable ({self.url}) : lancez start.bat.") from e
        except requests.Timeout as e:
            raise AnalyzeError(f"ppe-service n'a pas répondu en {self.timeout_s:.0f} s (image très grande, ou mémoire insuffisante).") from e
        if not r.ok:
            raise AnalyzeError(f"Échec de la détection EPI (HTTP {r.status_code}) : {r.text[:300]}")
        return r.json()
