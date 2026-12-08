"""Orchestrator client with readable errors."""

import io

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
            raise AnalyzeError(f"Cannot reach the orchestrator at {self.url}. Is `docker compose up` running?") from e
        except requests.Timeout as e:
            raise AnalyzeError(f"The orchestrator did not answer within {self.timeout_s:.0f} s.") from e
        if not r.ok:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            raise AnalyzeError(f"Analysis failed (HTTP {r.status_code}): {detail}")
        return r.json()

    def zones(self) -> list[dict] | None:
        """Zone polygons, or None if they cannot be loaded."""
        try:
            return self.session.get(f"{self.url}/v1/zones", timeout=10).json()
        except (requests.RequestException, ValueError):
            return None
