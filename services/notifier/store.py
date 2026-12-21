"""SQLite storage of the notifier: recipients, every message sent (delivery log, also used to send each alert
only once per recipient, channel and event), and the Telegram update offset."""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path

from shared.schemas import Notification, Recipient

SCHEMA = """
CREATE TABLE IF NOT EXISTS recipients (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sent (
    id INTEGER PRIMARY KEY AUTOINCREMENT, alert_id TEXT, recipient_id TEXT NOT NULL, channel TEXT NOT NULL,
    event TEXT NOT NULL, at TEXT NOT NULL, ok INTEGER NOT NULL, detail TEXT NOT NULL DEFAULT '',
    chat_id INTEGER, message_id INTEGER);
CREATE INDEX IF NOT EXISTS sent_by_alert ON sent (alert_id);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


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

    # recipients
    def put(self, r: Recipient) -> Recipient:
        self._run("INSERT OR REPLACE INTO recipients VALUES (?, ?)", (r.id, r.model_dump_json()))
        return r

    def recipient(self, rid: str) -> Recipient | None:
        rows = self._run("SELECT data FROM recipients WHERE id = ?", (rid,))
        return Recipient.model_validate_json(rows[0]["data"]) if rows else None

    def recipients(self) -> list[Recipient]:
        return [Recipient.model_validate_json(r["data"]) for r in self._run("SELECT data FROM recipients ORDER BY id")]

    def delete(self, rid: str) -> None:
        self._run("DELETE FROM recipients WHERE id = ?", (rid,))

    def by_chat(self, chat_id: int) -> Recipient | None:
        return next((r for r in self.recipients() if r.telegram_chat_id == chat_id and r.enabled), None)

    # delivery log
    def was_sent(self, alert_id: str, recipient_id: str, channel: str, event: str) -> bool:
        return bool(self._run("SELECT 1 FROM sent WHERE alert_id = ? AND recipient_id = ? AND channel = ? "
                              "AND event = ? AND ok = 1", (alert_id, recipient_id, channel, event)))

    def attempts(self, alert_id: str, recipient_id: str, channel: str, event: str) -> int:
        return self._run("SELECT COUNT(*) AS n FROM sent WHERE alert_id = ? AND recipient_id = ? AND channel = ? "
                         "AND event = ?", (alert_id, recipient_id, channel, event))[0]["n"]

    def log(self, n: Notification, chat_id: int | None = None, message_id: int | None = None) -> None:
        self._run("INSERT INTO sent (alert_id, recipient_id, channel, event, at, ok, detail, chat_id, message_id) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (n.alert_id, n.recipient_id, n.channel, n.event, n.at.isoformat(), int(n.ok), n.detail, chat_id,
                   message_id))

    def messages(self, alert_id: str) -> list[tuple[int, int]]:
        """Telegram messages sent about an alert: (chat_id, message_id), to remove their buttons once decided."""
        rows = self._run("SELECT chat_id, message_id FROM sent WHERE alert_id = ? AND channel = 'telegram' AND ok = 1 "
                         "AND message_id IS NOT NULL", (alert_id,))
        return [(r["chat_id"], r["message_id"]) for r in rows]

    def log_entries(self, alert_id: str | None = None, since: datetime | None = None,
                    limit: int = 200) -> list[Notification]:
        where, args = [], []
        if alert_id is not None:
            where.append("alert_id = ?")
            args.append(alert_id)
        rows = self._run("SELECT alert_id, recipient_id, channel, event, at, ok, detail FROM sent"
                         + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC", tuple(args))
        out = [Notification(**{**dict(r), "ok": bool(r["ok"])}) for r in rows]
        if since is not None:
            out = [n for n in out if n.at >= since]
        return out[:limit]

    # key / value state
    def get(self, key: str, default: str = "") -> str:
        rows = self._run("SELECT value FROM state WHERE key = ?", (key,))
        return rows[0]["value"] if rows else default

    def set(self, key: str, value: str) -> None:
        self._run("INSERT OR REPLACE INTO state VALUES (?, ?)", (key, value))


def new_id() -> str:
    return f"rc-{uuid.uuid4().hex[:10]}"
