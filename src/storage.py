"""SQLite3 (WAL mode) persistent storage for HSA Exam Slot Monitor."""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import sqlite3
import threading
import time
from typing import Any

logger = logging.getLogger("hsa_monitor.storage")

@dataclass(slots=True)
class SlotRecord:
    """Normalized HSA exam registration slot."""

    slot_key: str
    period_id: str
    period_name: str
    batch_id: str
    batch_name: str
    location_id: str
    location_name: str
    location_address: str
    province_code: str
    province_name: str
    slot_id: str
    slot_code: str
    slot_name: str
    exam_date: str
    exam_time: str
    registered_slots: int
    number_of_seats: int
    available_seats: int | None
    display_status: str
    is_available: bool
    matches_filter: bool
    raw: dict[str, Any]


class StateDB:
    """SQLite3 (WAL mode) storage for session, slots, per-profile dedupe, events, and metadata."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._event_insert_count = 0
        self._conn = sqlite3.connect(db_path, timeout=15.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.execute("PRAGMA busy_timeout=5000;")
            cur.execute("PRAGMA wal_autocheckpoint=100;")
            cur.execute("PRAGMA journal_size_limit=1048576;")

            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS session_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    account_id TEXT NOT NULL DEFAULT '',
                    token TEXT NOT NULL DEFAULT '',
                    cookies_json TEXT NOT NULL DEFAULT '[]',
                    updated_at REAL NOT NULL DEFAULT 0,
                    expires_at REAL NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS slots (
                    slot_key TEXT PRIMARY KEY,
                    period_id TEXT NOT NULL DEFAULT '',
                    period_name TEXT NOT NULL DEFAULT '',
                    batch_id TEXT NOT NULL DEFAULT '',
                    batch_name TEXT NOT NULL DEFAULT '',
                    location_id TEXT NOT NULL DEFAULT '',
                    location_name TEXT NOT NULL DEFAULT '',
                    location_address TEXT NOT NULL DEFAULT '',
                    province_code TEXT NOT NULL DEFAULT '',
                    province_name TEXT NOT NULL DEFAULT '',
                    slot_id TEXT NOT NULL DEFAULT '',
                    slot_code TEXT NOT NULL DEFAULT '',
                    slot_name TEXT NOT NULL DEFAULT '',
                    exam_date TEXT NOT NULL DEFAULT '',
                    exam_time TEXT NOT NULL DEFAULT '',
                    registered_slots INTEGER NOT NULL DEFAULT 0,
                    number_of_seats INTEGER NOT NULL DEFAULT 0,
                    available_seats INTEGER NULL,
                    display_status TEXT NOT NULL DEFAULT 'OPEN',
                    is_available INTEGER NOT NULL DEFAULT 0,
                    matches_filter INTEGER NOT NULL DEFAULT 1,
                    notified_at REAL NULL,
                    last_seen_at REAL NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL DEFAULT 0,
                    raw_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_slots_available
                    ON slots (is_available, matches_filter, available_seats DESC);

                CREATE TABLE IF NOT EXISTS profile_notifications (
                    profile_id TEXT NOT NULL,
                    slot_key TEXT NOT NULL,
                    notified_at REAL NOT NULL,
                    PRIMARY KEY (profile_id, slot_key)
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    level TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_events_created
                    ON events (created_at DESC);

                CREATE TABLE IF NOT EXISTS bot_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            existing_cols = {row["name"] for row in cur.execute("PRAGMA table_info(slots)").fetchall()}
            for col_name, col_ddl in (
                ("location_address", "TEXT NOT NULL DEFAULT ''"),
                ("province_code", "TEXT NOT NULL DEFAULT ''"),
                ("province_name", "TEXT NOT NULL DEFAULT ''"),
                ("slot_code", "TEXT NOT NULL DEFAULT ''"),
                ("display_status", "TEXT NOT NULL DEFAULT 'OPEN'"),
            ):
                if col_name not in existing_cols:
                    cur.execute(f"ALTER TABLE slots ADD COLUMN {col_name} {col_ddl}")
            self._conn.commit()
        logger.info("SQLite WAL database ready at %s", self.db_path)

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            except sqlite3.Error:
                pass
            self._conn.close()

    # --- Meta helpers ---

    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute("SELECT value FROM bot_meta WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row is not None else default

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO bot_meta (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )
            self._conn.commit()

    def get_meta_json(self, key: str, default: Any = None) -> Any:
        raw = self.get_meta(key, "")
        if not raw:
            return default
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return default

    def set_meta_json(self, key: str, value: Any) -> None:
        self.set_meta(key, json.dumps(value, ensure_ascii=False))

    # --- Session persistence ---

    def load_session(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT account_id, token, cookies_json, updated_at, expires_at "
                "FROM session_state WHERE id = 1"
            ).fetchone()
            if row is None:
                return None
            try:
                cookies = json.loads(row["cookies_json"] or "[]")
            except json.JSONDecodeError:
                cookies = []
            if not row["token"] and not cookies:
                return None
            return {
                "account_id": row["account_id"],
                "token": row["token"],
                "cookies": cookies,
                "updated_at": float(row["updated_at"]),
                "expires_at": float(row["expires_at"]),
            }

    def save_session(
        self, account_id: str, token: str, cookies: list[dict[str, Any]], max_age_seconds: float
    ) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO session_state (id, account_id, token, cookies_json, updated_at, expires_at)
                VALUES (1, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    account_id = excluded.account_id,
                    token = excluded.token,
                    cookies_json = excluded.cookies_json,
                    updated_at = excluded.updated_at,
                    expires_at = excluded.expires_at
                """,
                (account_id, token, json.dumps(cookies, ensure_ascii=False), now, now + max_age_seconds),
            )
            self._conn.commit()

    def clear_session(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM session_state WHERE id = 1")
            self._conn.commit()

    # --- Slot state & per-profile dedupe ---

    def upsert_slot(self, slot: SlotRecord, now: float) -> None:
        """Upsert slot; if slot becomes unavailable, clear notified_at & all profile notifications."""
        raw_json = json.dumps(slot.raw, ensure_ascii=False)
        with self._lock:
            existing = self._conn.execute(
                "SELECT notified_at FROM slots WHERE slot_key = ?", (slot.slot_key,)
            ).fetchone()
            prev_notified_at = existing["notified_at"] if existing is not None else None
            new_notified_at = prev_notified_at if slot.is_available else None

            if not slot.is_available:
                self._conn.execute(
                    "DELETE FROM profile_notifications WHERE slot_key = ?", (slot.slot_key,)
                )

            self._conn.execute(
                """
                INSERT INTO slots (
                    slot_key, period_id, period_name, batch_id, batch_name,
                    location_id, location_name, location_address,
                    province_code, province_name,
                    slot_id, slot_code, slot_name, exam_date, exam_time,
                    registered_slots, number_of_seats, available_seats,
                    display_status, is_available, matches_filter,
                    notified_at, last_seen_at, updated_at, raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slot_key) DO UPDATE SET
                    period_id = excluded.period_id,
                    period_name = excluded.period_name,
                    batch_id = excluded.batch_id,
                    batch_name = excluded.batch_name,
                    location_id = excluded.location_id,
                    location_name = excluded.location_name,
                    location_address = excluded.location_address,
                    province_code = excluded.province_code,
                    province_name = excluded.province_name,
                    slot_id = excluded.slot_id,
                    slot_code = excluded.slot_code,
                    slot_name = excluded.slot_name,
                    exam_date = excluded.exam_date,
                    exam_time = excluded.exam_time,
                    registered_slots = excluded.registered_slots,
                    number_of_seats = excluded.number_of_seats,
                    available_seats = excluded.available_seats,
                    display_status = excluded.display_status,
                    is_available = excluded.is_available,
                    matches_filter = excluded.matches_filter,
                    notified_at = excluded.notified_at,
                    last_seen_at = excluded.last_seen_at,
                    updated_at = excluded.updated_at,
                    raw_json = excluded.raw_json
                """,
                (
                    slot.slot_key,
                    slot.period_id,
                    slot.period_name,
                    slot.batch_id,
                    slot.batch_name,
                    slot.location_id,
                    slot.location_name,
                    slot.location_address,
                    slot.province_code,
                    slot.province_name,
                    slot.slot_id,
                    slot.slot_code,
                    slot.slot_name,
                    slot.exam_date,
                    slot.exam_time,
                    slot.registered_slots,
                    slot.number_of_seats,
                    slot.available_seats,
                    slot.display_status,
                    1 if slot.is_available else 0,
                    1 if slot.matches_filter else 0,
                    new_notified_at,
                    now,
                    now,
                    raw_json,
                ),
            )
            self._conn.commit()

    def is_profile_notified(self, profile_id: str, slot_key: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM profile_notifications WHERE profile_id = ? AND slot_key = ?",
                (profile_id, slot_key),
            ).fetchone()
            return row is not None

    def mark_profile_slots_notified(
        self, profile_id: str, slot_keys: list[str], notified_at: float | None = None
    ) -> None:
        if not slot_keys:
            return
        ts = notified_at if notified_at is not None else time.time()
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO profile_notifications (profile_id, slot_key, notified_at)
                VALUES (?, ?, ?)
                ON CONFLICT(profile_id, slot_key) DO UPDATE SET notified_at = excluded.notified_at
                """,
                [(profile_id, k, ts) for k in slot_keys],
            )
            placeholders = ",".join("?" for _ in slot_keys)
            self._conn.execute(
                f"UPDATE slots SET notified_at = ?, updated_at = ? WHERE slot_key IN ({placeholders})",
                [ts, ts, *slot_keys],
            )
            self._conn.commit()

    def clear_slot_notifications(self, slot_key: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM profile_notifications WHERE slot_key = ?", (slot_key,))
            self._conn.execute("UPDATE slots SET notified_at = NULL WHERE slot_key = ?", (slot_key,))
            self._conn.commit()

    def delete_profile_notifications(self, profile_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM profile_notifications WHERE profile_id = ?", (profile_id,))
            self._conn.commit()

    def mark_unseen_slots_unavailable(self, seen_keys: set[str], now: float) -> int:
        with self._lock:
            rows = self._conn.execute(
                "SELECT slot_key FROM slots WHERE is_available = 1 OR notified_at IS NOT NULL"
            ).fetchall()
            stale_keys = [r["slot_key"] for r in rows if r["slot_key"] not in seen_keys]
            if not stale_keys:
                return 0
            placeholders = ",".join("?" for _ in stale_keys)
            self._conn.execute(
                f"DELETE FROM profile_notifications WHERE slot_key IN ({placeholders})",
                stale_keys,
            )
            self._conn.execute(
                f"""
                UPDATE slots
                SET is_available = 0,
                    available_seats = 0,
                    display_status = 'CLOSED',
                    notified_at = NULL,
                    updated_at = ?
                WHERE slot_key IN ({placeholders})
                """,
                [now, *stale_keys],
            )
            self._conn.commit()
            return len(stale_keys)

    def get_slots(self, available_only: bool = False) -> list[dict[str, Any]]:
        query = """
            SELECT slot_key, period_id, period_name, batch_id, batch_name,
                   location_id, location_name, location_address,
                   province_code, province_name,
                   slot_id, slot_code, slot_name, exam_date, exam_time,
                   registered_slots, number_of_seats, available_seats,
                   display_status, is_available, matches_filter,
                   notified_at, last_seen_at, updated_at
            FROM slots
        """
        if available_only:
            query += " WHERE is_available = 1"
        query += (
            " ORDER BY is_available DESC, matches_filter DESC, "
            "COALESCE(available_seats, 999999) DESC, period_name ASC, "
            "province_name ASC, location_name ASC, exam_date ASC, slot_name ASC"
        )
        with self._lock:
            rows = self._conn.execute(query).fetchall()
            return [dict(row) for row in rows]

    def get_locations_summary(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT location_id, location_name, location_address, province_code, province_name,
                       COUNT(*) AS total_slots,
                       SUM(CASE WHEN is_available = 1 THEN 1 ELSE 0 END) AS available_slots,
                       SUM(CASE WHEN is_available = 1 AND matches_filter = 1 THEN 1 ELSE 0 END) AS matching_slots
                FROM slots
                GROUP BY location_id, location_name, location_address, province_code, province_name
                ORDER BY available_slots DESC, province_name ASC, location_name ASC
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def get_slot_counts(self) -> dict[str, int]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN is_available = 1 THEN 1 ELSE 0 END) AS available,
                    SUM(CASE WHEN is_available = 1 AND matches_filter = 1 THEN 1 ELSE 0 END) AS matching_available,
                    SUM(CASE WHEN notified_at IS NOT NULL THEN 1 ELSE 0 END) AS notified
                FROM slots
                """
            ).fetchone()
            return {
                "total": int(row["total"] or 0),
                "available": int(row["available"] or 0),
                "matching_available": int(row["matching_available"] or 0),
                "notified": int(row["notified"] or 0),
            }

    # --- Event log ---

    def add_event(
        self,
        level: str,
        event_type: str,
        message: str,
        details: dict[str, Any] | None = None,
        max_events: int = 500,
    ) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                "INSERT INTO events (created_at, level, event_type, message, details_json) VALUES (?, ?, ?, ?, ?)",
                (now, level.upper(), event_type, message, json.dumps(details or {}, ensure_ascii=False)),
            )
            self._event_insert_count += 1
            if self._event_insert_count % 50 == 0:
                self._conn.execute(
                    "DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT ?)",
                    (max_events,),
                )
            self._conn.commit()

    def get_events(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(200, limit))
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, created_at, level, event_type, message, details_json FROM events ORDER BY id DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                try:
                    details = json.loads(r["details_json"] or "{}")
                except json.JSONDecodeError:
                    details = {}
                out.append({
                    "id": r["id"],
                    "created_at": r["created_at"],
                    "level": r["level"],
                    "event_type": r["event_type"],
                    "message": r["message"],
                    "details": details,
                })
            return out


