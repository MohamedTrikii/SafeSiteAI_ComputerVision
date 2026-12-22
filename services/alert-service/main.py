"""alert-service: cameras, zone rules, alerts and decisions of the HSE console (contract 0.4.0, #26).

camera-worker posts one Observation per analysed frame. The service applies the camera's zone rules, confirms a
violation on k of the last n analyses, saves the evidence, and keeps each alert's lifecycle with an audit trail.
Routes and models: docs/api-contracts.md, section alert-service.

Environment                Default                   Meaning
-------------------------  ------------------------  ---------------------------------------------------------------
ALERT_DB                   data/alerts.db            SQLite file (``/app/data`` in Docker, a volume)
EVIDENCE_DIR               data/evidence             annotated frames and close-ups, one folder per alert
CONFIRM_K / CONFIRM_N      3 / 5                     an alert needs the violation on k of the last n analyses
COOLDOWN_S                 600                       no new alert for the same camera / rule / person meanwhile
ESCALATION_DANGER_S        120                       a ``new`` danger alert is escalated after this many seconds
ESCALATION_WARNING_S       300                       same for a warning
ESCALATION_CHECK_S         15                        how often escalations are checked
SITE_TZ                    Africa/Tunis              time zone of the zone rules' active hours
RETENTION_DAYS             90                        evidence of rejected / closed alerts is deleted after this many
                                                     days (0 = kept); the alert and its audit trail stay
WORKER_TOKEN               (empty: closed)           shared secret of camera-worker for the /internal routes
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import shutil
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import hmac

from fastapi import Body, FastAPI, File, Form, Header, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError

from confirm import Confirmer, Raise, Update
from evidence import save as save_evidence
from review import export as export_reviews
from review import save_review
from rules import violations, zone_checks
from shared.schemas import (
    ALERT_TRANSITIONS,
    Alert,
    AlertStatus,
    Camera,
    CameraCreate,
    CameraStatus,
    Decision,
    HealthResponse,
    Observation,
    Severity,
    ZoneDayStats,
    ZoneRule,
    ZoneRuleCreate,
)
from store import Store, new_id

SERVICE_NAME = "alert-service"
HERE = Path(__file__).resolve().parent
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(SERVICE_NAME)

_CREDENTIALS = re.compile(r"^([a-zA-Z][\w+.-]*://)[^/@]+@")
SYSTEM = "alert-service"         # author of automatic status changes in the audit trail


def env_float(name: str, default: float) -> float:
    v = os.getenv(name, "").strip()
    return float(v) if v else default


class Service:
    """Everything the routes share; built once by create_app (a fresh one per test)."""

    def __init__(self, db: str, evidence_dir: str, k: int, n: int, cooldown_s: float,
                 escalation_s: dict[str, float], tz: str, worker_token: str = "", retention_days: float = 90):
        self.store = Store(db)
        self.worker_token = worker_token
        self.evidence_dir = Path(evidence_dir)
        self.confirmer = Confirmer(k, n, cooldown_s)
        self.escalation_s = escalation_s
        self.tz = ZoneInfo(tz)
        self.retention = timedelta(days=retention_days) if retention_days > 0 else None

    @classmethod
    def from_env(cls) -> "Service":
        return cls(db=os.getenv("ALERT_DB", str(HERE / "data" / "alerts.db")),
                   evidence_dir=os.getenv("EVIDENCE_DIR", str(HERE / "data" / "evidence")),
                   k=int(env_float("CONFIRM_K", 3)), n=int(env_float("CONFIRM_N", 5)),
                   cooldown_s=env_float("COOLDOWN_S", 600),
                   escalation_s={"danger": env_float("ESCALATION_DANGER_S", 120),
                                 "warning": env_float("ESCALATION_WARNING_S", 300)},
                   tz=os.getenv("SITE_TZ", "Africa/Tunis"),
                   worker_token=os.getenv("WORKER_TOKEN", "").strip(),
                   retention_days=env_float("RETENTION_DAYS", 90))

    # lifecycle -----------------------------------------------------------------------------------------------
    def move(self, alert: Alert, to: str, by: str, note: str = "", **changes) -> Alert:
        if to not in ALERT_TRANSITIONS[alert.status]:
            raise HTTPException(409, f"alert {alert.id} is {alert.status}: cannot become {to}")
        new = Alert.model_validate({**alert.model_dump(), **changes, "status": to})
        self.store.put_alert(new)
        self.store.log(alert.id, alert.status, to, by, note)
        return new

    def escalate_due(self, now: datetime | None = None) -> list[Alert]:
        now = now or datetime.now(timezone.utc)
        done = []
        for a in self.store.alerts(status="new", limit=10_000):
            if now - a.confirmed_at >= timedelta(seconds=self.escalation_s[a.severity]):
                done.append(self.move(a, "escalated", SYSTEM, f"no reaction within {self.escalation_s[a.severity]:g} s"))
        return done

    # observations --------------------------------------------------------------------------------------------
    def purge(self, now: datetime | None = None) -> list[str]:
        """Delete the evidence of finished alerts older than the retention period (P15: retention)."""
        if self.retention is None:
            return []
        limit = (now or datetime.now(timezone.utc)) - self.retention
        done = []
        for status in ("rejected", "closed"):
            for a in self.store.alerts(status=status, limit=1_000_000):
                folder = self.evidence_dir / a.id
                if a.last_seen < limit and folder.is_dir():
                    shutil.rmtree(folder, ignore_errors=True)
                    self.store.log(a.id, a.status, a.status, SYSTEM,
                                   f"evidence deleted: retention {self.retention.days} days")
                    done.append(a.id)
        return done

    def observe(self, obs: Observation, image: Image.Image) -> list[Alert]:
        cam = self.store.camera(obs.camera_id)
        if cam is None:
            raise HTTPException(404, f"unknown camera {obs.camera_id}")
        self.store.put_camera(cam.model_copy(update={"status": "online", "last_frame_at": obs.captured_at}))
        if not cam.enabled:
            return []
        rules = {r.id: r for r in self.store.rules(cam.id)}
        found = violations(list(rules.values()), obs.analysis, obs.captured_at, self.tz)
        day = obs.captured_at.astimezone(self.tz).date()
        for rule_id, (checked, bad) in zone_checks(list(rules.values()), obs.analysis, obs.captured_at, self.tz,
                                                   found).items():
            self.store.count(cam.id, rule_id, day, checked, bad)
        persons = [tuple(p.box) for p in obs.analysis.persons]
        out = []
        for ev in self.confirmer.observe(cam.id, obs.captured_at, found):
            if isinstance(ev, Raise):
                v, aid = ev.violation, new_id("al")
                snapshot, crop = save_evidence(image, self.evidence_dir / aid, rules[v.rule_id].polygon, persons,
                                               v.box, v.detail)
                if v.kind == "missing_ppe" and v.person_id is not None:     # training close-up (P15)
                    save_review(image, self.evidence_dir / aid, obs.analysis, v.person_id)
                alert = Alert(id=aid, camera_id=cam.id, rule_id=v.rule_id, kind=v.kind, severity=v.severity,
                              person_track_id=v.track_id, missing=list(v.missing), detail=v.detail,
                              first_seen=ev.first_seen, confirmed_at=ev.confirmed_at, last_seen=ev.confirmed_at,
                              snapshot=f"/v1/alerts/{aid}/snapshot.jpg",
                              crop=f"/v1/alerts/{aid}/crop.jpg" if crop else None)
                self.store.put_alert(alert)
                self.store.log(aid, None, "new", SYSTEM, v.detail, at=ev.confirmed_at)
                self.confirmer.raised(cam.id, v.key, aid, ev.confirmed_at)
                log.info("alert %s %s %s: %s", aid, alert.severity, cam.id, v.detail)
                out.append(alert)
            elif isinstance(ev, Update):
                a = self.store.alert(ev.alert_id)
                if a is not None and a.status not in ("rejected", "closed") and ev.last_seen > a.last_seen:
                    a = self.store.put_alert(a.model_copy(update={"last_seen": ev.last_seen}))
                    out.append(a)
        return out


def mask(cam: Camera) -> Camera:
    return cam.model_copy(update={"url": _CREDENTIALS.sub(r"\1***@", cam.url)})


def create_app(service: Service | None = None) -> FastAPI:
    svc = service or Service.from_env()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        async def escalation_loop():
            purged_at = 0.0
            while True:
                await asyncio.sleep(env_float("ESCALATION_CHECK_S", 15))
                try:
                    for a in svc.escalate_due():
                        log.warning("alert %s escalated", a.id)
                    if asyncio.get_running_loop().time() - purged_at >= 3600:      # retention: once an hour
                        purged_at = asyncio.get_running_loop().time()
                        if done := svc.purge():
                            log.info("retention: evidence of %d alerts deleted", len(done))
                except Exception:              # keep the loop alive; the next round retries
                    log.exception("escalation / retention check failed")
        task = asyncio.create_task(escalation_loop())
        log.info("ready: k=%d of n=%d, cooldown %g s, escalation %s, site time zone %s",
                 svc.confirmer.k, svc.confirmer.n, svc.confirmer.cooldown_s, svc.escalation_s, svc.tz)
        yield
        task.cancel()

    app = FastAPI(title="SafeSiteAI alert-service", version="0.4.0", lifespan=lifespan)
    app.state.service = svc

    def get_camera(camera_id: str) -> Camera:
        cam = svc.store.camera(camera_id)
        if cam is None:
            raise HTTPException(404, f"unknown camera {camera_id}")
        return cam

    def get_alert(alert_id: str) -> Alert:
        a = svc.store.alert(alert_id)
        if a is None:
            raise HTTPException(404, f"unknown alert {alert_id}")
        return a

    def check_worker(token: str | None) -> None:
        if not svc.worker_token:
            raise HTTPException(403, "internal routes closed: set WORKER_TOKEN on alert-service and camera-worker")
        if token is None or not hmac.compare_digest(token, svc.worker_token):
            raise HTTPException(401, "bad or missing X-Worker-Token")

    @app.get("/health", response_model=HealthResponse)
    def health():
        return HealthResponse(service=SERVICE_NAME)

    # cameras -------------------------------------------------------------------------------------------------
    @app.get("/v1/cameras", response_model=list[Camera])
    def list_cameras():
        return [mask(c) for c in svc.store.cameras()]

    @app.post("/v1/cameras", response_model=Camera, status_code=201)
    def add_camera(body: CameraCreate):
        return mask(svc.store.put_camera(Camera(id=new_id("cam"), **body.model_dump())))

    @app.get("/v1/cameras/{camera_id}", response_model=Camera)
    def read_camera(camera_id: str):
        return mask(get_camera(camera_id))

    @app.patch("/v1/cameras/{camera_id}", response_model=Camera)
    def edit_camera(camera_id: str, patch: dict = Body(...)):
        cam = get_camera(camera_id)
        allowed = set(CameraCreate.model_fields)
        if unknown := set(patch) - allowed:
            raise HTTPException(422, f"cannot change {sorted(unknown)}; allowed: {sorted(allowed)}")
        if "***" in str(patch.get("url", "")):
            patch.pop("url")                   # the masked URL sent back: keep the stored one
        try:
            new = Camera.model_validate({**cam.model_dump(), **patch})
        except ValidationError as e:
            raise HTTPException(422, e.errors(include_url=False)) from None
        if not new.enabled:
            svc.confirmer.forget_camera(camera_id)
        return mask(svc.store.put_camera(new))

    @app.delete("/v1/cameras/{camera_id}", status_code=204)
    def remove_camera(camera_id: str):
        get_camera(camera_id)
        svc.store.delete_camera(camera_id)
        svc.confirmer.forget_camera(camera_id)
        return Response(status_code=204)

    # internal routes of camera-worker (#25): full stream URLs, offline status. Token in X-Worker-Token.
    @app.get("/internal/cameras", response_model=list[Camera])
    def worker_cameras(x_worker_token: str | None = Header(None)):
        check_worker(x_worker_token)
        return svc.store.cameras()

    @app.post("/internal/cameras/{camera_id}/status", response_model=Camera)
    def worker_status(camera_id: str, status: CameraStatus = Body(..., embed=True),
                      x_worker_token: str | None = Header(None)):
        check_worker(x_worker_token)
        cam = get_camera(camera_id)
        if cam.status != status:
            log.warning("camera %s %s -> %s", camera_id, cam.status, status)
        return mask(svc.store.put_camera(cam.model_copy(update={"status": status})))

    # zone rules ----------------------------------------------------------------------------------------------
    @app.get("/v1/cameras/{camera_id}/rules", response_model=list[ZoneRule])
    def list_rules(camera_id: str):
        get_camera(camera_id)
        return svc.store.rules(camera_id)

    @app.post("/v1/cameras/{camera_id}/rules", response_model=ZoneRule, status_code=201)
    def add_rule(camera_id: str, body: ZoneRuleCreate):
        get_camera(camera_id)
        return svc.store.put_rule(ZoneRule(id=new_id("r"), camera_id=camera_id, **body.model_dump()))

    @app.patch("/v1/rules/{rule_id}", response_model=ZoneRule)
    def edit_rule(rule_id: str, patch: dict = Body(...)):
        rule = svc.store.rule(rule_id)
        if rule is None:
            raise HTTPException(404, f"unknown rule {rule_id}")
        allowed = set(ZoneRuleCreate.model_fields)
        if unknown := set(patch) - allowed:
            raise HTTPException(422, f"cannot change {sorted(unknown)}; allowed: {sorted(allowed)}")
        try:
            return svc.store.put_rule(ZoneRule.model_validate({**rule.model_dump(), **patch}))
        except ValidationError as e:
            raise HTTPException(422, e.errors(include_url=False)) from None

    @app.delete("/v1/rules/{rule_id}", status_code=204)
    def remove_rule(rule_id: str):
        if svc.store.rule(rule_id) is None:
            raise HTTPException(404, f"unknown rule {rule_id}")
        svc.store.delete_rule(rule_id)
        return Response(status_code=204)

    # observations --------------------------------------------------------------------------------------------
    @app.post("/v1/observations")
    def post_observation(image: UploadFile = File(...), observation: str = Form(...)):
        try:
            obs = Observation.model_validate_json(observation)
        except ValidationError as e:
            raise HTTPException(422, e.errors(include_url=False)) from None
        try:
            img = Image.open(io.BytesIO(image.file.read()))
            img.load()
        except (UnidentifiedImageError, OSError):
            raise HTTPException(422, "image: not a readable jpg / png") from None
        return {"alerts": [a.model_dump(mode="json") for a in svc.observe(obs, img)]}

    @app.get("/v1/stats", response_model=list[ZoneDayStats])
    def zone_stats(since: date | None = None, camera_id: str | None = None):
        return svc.store.stats(since, camera_id)

    # alerts --------------------------------------------------------------------------------------------------
    @app.get("/v1/alerts", response_model=list[Alert])
    def list_alerts(status: AlertStatus | None = None, camera_id: str | None = None, severity: Severity | None = None,
                    since: datetime | None = None, limit: int = Query(50, ge=1, le=1000)):
        if since is not None and since.tzinfo is None:
            raise HTTPException(422, "since: give a time zone, e.g. 2026-12-21T09:00:00+01:00")
        return svc.store.alerts(status, camera_id, severity, since, limit)

    @app.get("/v1/alerts/{alert_id}", response_model=Alert)
    def read_alert(alert_id: str):
        return get_alert(alert_id)

    @app.get("/v1/alerts/{alert_id}/history")
    def alert_history(alert_id: str):
        get_alert(alert_id)
        return svc.store.history(alert_id)

    @app.post("/v1/alerts/{alert_id}/seen", response_model=Alert)
    def mark_seen(alert_id: str, by: str = Query("console")):
        return svc.move(get_alert(alert_id), "seen", by)

    @app.post("/v1/alerts/{alert_id}/decision", response_model=Alert)
    def decide(alert_id: str, decision: Decision):
        a = get_alert(alert_id)
        if a.status in ("new", "escalated"):            # decided straight from a notification
            a = svc.move(a, "seen", decision.by, "decided from a notification")
        to = "confirmed" if decision.verdict == "true_violation" else "rejected"
        note = decision.action if to == "confirmed" else decision.reason
        return svc.move(a, to, decision.by, f"{note}: {decision.comment}" if decision.comment else note,
                        decision=decision)

    @app.post("/v1/alerts/{alert_id}/close", response_model=Alert)
    def close(alert_id: str, by: str = Query("console")):
        return svc.move(get_alert(alert_id), "closed", by)

    @app.get("/v1/alerts/{alert_id}/{name}.jpg")
    def evidence(alert_id: str, name: str):
        if name not in ("snapshot", "crop"):
            raise HTTPException(404, "evidence: snapshot or crop")
        get_alert(alert_id)
        path = svc.evidence_dir / alert_id / f"{name}.jpg"
        if not path.is_file():
            raise HTTPException(404, f"no {name} for alert {alert_id}")
        return FileResponse(path, media_type="image/jpeg")

    # training data (P15) -----------------------------------------------------------------------------------
    @app.get("/v1/export")
    def export(since: datetime | None = None, until: datetime | None = None, camera_id: str | None = None):
        """Reviewed missing-PPE alerts as a COCO zip for kaggle/ppe/prepare_ppe_data.ipynb (source "field")."""
        for name, t in (("since", since), ("until", until)):
            if t is not None and t.tzinfo is None:
                raise HTTPException(422, f"{name}: give a time zone, e.g. 2026-12-21T09:00:00+01:00")
        done = [a for s in ("confirmed", "closed", "rejected")
                for a in svc.store.alerts(status=s, camera_id=camera_id, since=since, limit=1_000_000)
                if until is None or a.confirmed_at < until]
        data, summary = export_reviews(done, svc.evidence_dir)
        log.info("export: %d reviewed alerts, %d images, %d boxes", summary["alerts"], summary["images"],
                 summary["boxes"])
        return Response(data, media_type="application/zip", headers={
            "Content-Disposition": 'attachment; filename="safesiteai-field-reviews.zip"',
            "X-Export-Images": str(summary["images"])})

    return app


app = create_app() if os.getenv("ALERT_SERVICE_NO_APP") != "1" else None
