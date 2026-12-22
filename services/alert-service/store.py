"""SQLite storage: cameras, zone rules, alerts, and the log of every alert status change (audit trail).

Each row keeps the model as JSON plus the columns used for filtering. Python's sqlite3, one connection shared by the
request threads behind a lock (the console's load is a few requests per second).
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from shared.schemas import Alert, Camera, ZoneDayStats, ZoneRule

SCHEMA = """
CREATE TABLE IF NOT EXISTS cameras (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rules (id TEXT PRIMARY KEY, camera_id TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY, camera_id TEXT NOT NULL, status TEXT NOT NULL, severity TEXT NOT NULL,
    confirmed_at TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS alerts_by_time ON alerts (confirmed_at DESC);
CREATE TABLE IF NOT EXISTS alert_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, alert_id TEXT NOT NULL, at TEXT NOT NULL,
    from_status TEXT, to_status TEXT NOT NULL, by TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS zone_stats (
    camera_id TEXT NOT NULL, rule_id TEXT NOT NULL, day TEXT NOT NULL,
    analyses INTEGER NOT NULL, person_checks INTEGER NOT NULL, violations INTEGER NOT NULL,
    PRIMARY KEY (camera_id, rule_id, day));
"""


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


class Store:
    def __init__(self, path: str | Path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)

    def _run(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            rows = self._db.execute(sql, args).fetchall()
            self._db.commit()
            return rows

    # cameras
    def put_camera(self, cam: Camera) -> Camera:
        self._run("INSERT OR REPLACE INTO cameras VALUES (?, ?)", (cam.id, cam.model_dump_json()))
        return cam

    def camera(self, camera_id: str) -> Camera | None:
        rows = self._run("SELECT data FROM cameras WHERE id = ?", (camera_id,))
        return Camera.model_validate_json(rows[0]["data"]) if rows else None

    def cameras(self) -> list[Camera]:
        return [Camera.model_validate_json(r["data"]) for r in self._run("SELECT data FROM cameras ORDER BY id")]

    def delete_camera(self, camera_id: str) -> None:
        self._run("DELETE FROM rules WHERE camera_id = ?", (camera_id,))
        self._run("DELETE FROM cameras WHERE id = ?", (camera_id,))

    # zone rules
    def put_rule(self, rule: ZoneRule) -> ZoneRule:
        self._run("INSERT OR REPLACE INTO rules VALUES (?, ?, ?)", (rule.id, rule.camera_id, rule.model_dump_json()))
        return rule

    def rule(self, rule_id: str) -> ZoneRule | None:
        rows = self._run("SELECT data FROM rules WHERE id = ?", (rule_id,))
        return ZoneRule.model_validate_json(rows[0]["data"]) if rows else None

    def rules(self, camera_id: str) -> list[ZoneRule]:
        rows = self._run("SELECT data FROM rules WHERE camera_id = ? ORDER BY id", (camera_id,))
        return [ZoneRule.model_validate_json(r["data"]) for r in rows]

    def delete_rule(self, rule_id: str) -> None:
        self._run("DELETE FROM rules WHERE id = ?", (rule_id,))

    # alerts
    def put_alert(self, alert: Alert) -> Alert:
        self._run("INSERT OR REPLACE INTO alerts VALUES (?, ?, ?, ?, ?, ?)",
                  (alert.id, alert.camera_id, alert.status, alert.severity, alert.confirmed_at.isoformat(),
                   alert.model_dump_json()))
        return alert

    def alert(self, alert_id: str) -> Alert | None:
        rows = self._run("SELECT data FROM alerts WHERE id = ?", (alert_id,))
        return Alert.model_validate_json(rows[0]["data"]) if rows else None

    def alerts(self, status: str | None = None, camera_id: str | None = None, severity: str | None = None,
               since: datetime | None = None, limit: int = 50) -> list[Alert]:
        where, args = [], []
        for col, val in (("status", status), ("camera_id", camera_id), ("severity", severity)):
            if val is not None:
                where.append(f"{col} = ?")
                args.append(val)
        rows = self._run("SELECT data FROM alerts" + (" WHERE " + " AND ".join(where) if where else "")
                         + " ORDER BY confirmed_at DESC", tuple(args))
        out = [Alert.model_validate_json(r["data"]) for r in rows]
        if since is not None:            # compared as times, not as strings (offsets differ)
            out = [a for a in out if a.confirmed_at >= since]
        return out[:limit]

    # audit trail
    def log(self, alert_id: str, from_status: str | None, to_status: str, by: str, note: str = "",
            at: datetime | None = None) -> None:
        at = at or datetime.now(timezone.utc)
        self._run("INSERT INTO alert_log (alert_id, at, from_status, to_status, by, note) VALUES (?, ?, ?, ?, ?, ?)",
                  (alert_id, at.isoformat(), from_status, to_status, by, note))

    def history(self, alert_id: str) -> list[dict]:
        rows = self._run("SELECT at, from_status, to_status, by, note FROM alert_log WHERE alert_id = ? ORDER BY id",
                         (alert_id,))
        return [dict(r) for r in rows]

    # daily counters per zone (compliance rate)
    def count(self, camera_id: str, rule_id: str, day: date, person_checks: int, violations: int) -> None:
        self._run("INSERT INTO zone_stats VALUES (?, ?, ?, 1, ?, ?) ON CONFLICT (camera_id, rule_id, day) DO UPDATE "
                  "SET analyses = analyses + 1, person_checks = person_checks + excluded.person_checks, "
                  "violations = violations + excluded.violations",
                  (camera_id, rule_id, day.isoformat(), person_checks, violations))

    def stats(self, since: date | None = None, camera_id: str | None = None) -> list[ZoneDayStats]:
        where, args = [], []
        if since is not None:
            where.append("day >= ?")
            args.append(since.isoformat())
        if camera_id is not None:
            where.append("camera_id = ?")
            args.append(camera_id)
        rows = self._run("SELECT * FROM zone_stats" + (" WHERE " + " AND ".join(where) if where else "")
                         + " ORDER BY day, camera_id, rule_id", tuple(args))
        return [ZoneDayStats(**dict(r)) for r in rows]

    def close(self) -> None:
        with self._lock:
            self._db.close()
