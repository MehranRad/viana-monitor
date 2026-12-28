"""SQLite storage for processed notifications."""
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from app.processor import Notification

SCHEMA = """
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY,          -- Viana's notificationId
    operation_type INTEGER,
    category TEXT NOT NULL,
    event TEXT NOT NULL,
    label TEXT NOT NULL,
    text TEXT NOT NULL,
    raw_template TEXT NOT NULL,
    links TEXT NOT NULL,             -- JSON list
    created_at TEXT NOT NULL,        -- as sent by the API
    jalali_date TEXT NOT NULL,
    course TEXT,
    title TEXT,
    session_number INTEGER,
    mentioned_date TEXT,
    course_id INTEGER,
    item_id INTEGER,
    delivery_status TEXT NOT NULL CHECK (delivery_status IN ('baseline', 'pending', 'sent')),
    first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP  -- UTC
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


STATUS_COLUMNS = {"telegram": "delivery_status", "bale": "bale_status"}


def latest_notification(path: Path) -> sqlite3.Row | None:
    path = Path(path)
    if not path.exists():
        return None
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'notifications'").fetchone():
            return None
        return conn.execute(
            "SELECT * FROM notifications ORDER BY created_at DESC, id DESC LIMIT 1").fetchone()
    finally:
        conn.close()


class Database:
    def __init__(self, path: Path, bale: bool = False):
        self.path = Path(path)
        self.bale = bale
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _columns(self) -> set[str]:
        return {c["name"] for c in self.conn.execute("PRAGMA table_info(notifications)")}

    def _migrate(self) -> None:
        columns = self._columns()
        if "bale_status" in columns and "eitaa_status" not in columns:
            return
        if self.conn.execute("SELECT 1 FROM notifications LIMIT 1").fetchone():
            self._backup()
        with self._transaction():
            columns = self._columns()
            if "eitaa_status" in columns:
                self.conn.execute("ALTER TABLE notifications DROP COLUMN eitaa_status")
            if "bale_status" not in columns:
                self.conn.execute(
                    "ALTER TABLE notifications ADD COLUMN bale_status TEXT NOT NULL "
                    "DEFAULT 'baseline' CHECK (bale_status IN ('baseline', 'pending', 'sent'))")
                self.conn.execute(
                    "UPDATE notifications SET bale_status = 'pending' "
                    "WHERE delivery_status = 'pending'")

    def _backup(self) -> None:
        target = self.path.with_name(self.path.name + ".before-bale.db")
        if target.exists():
            return
        copy = sqlite3.connect(target)
        try:
            self.conn.backup(copy)
        finally:
            copy.close()

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def _transaction(self):
        """All writes inside succeed together, or none of them do."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    def get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def has_baseline(self) -> bool:
        return self.get_meta("baseline_done") == "1"

    def get(self, notification_id: int) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM notifications WHERE id = ?", (notification_id,)).fetchone()

    def counts(self, provider: str = "telegram") -> dict[str, int]:
        column = STATUS_COLUMNS[provider]
        rows = self.conn.execute(
            f"SELECT {column}, COUNT(*) FROM notifications GROUP BY {column}")
        return {status: count for status, count in rows}

    def pending(self, provider: str = "telegram") -> list[sqlite3.Row]:
        column = STATUS_COLUMNS[provider]
        return self.conn.execute(
            f"SELECT * FROM notifications WHERE {column} = 'pending' "
            "ORDER BY created_at, id").fetchall()

    def mark_sent(self, notification_id: int, provider: str = "telegram") -> None:
        column = STATUS_COLUMNS[provider]
        with self._transaction():
            self.conn.execute(
                f"UPDATE notifications SET {column} = 'sent' "
                f"WHERE id = ? AND {column} = 'pending'", (notification_id,))

    def save(self, notes: list[Notification], newest_first: bool = False) -> tuple[bool, list[int]]:
        """Store unseen notifications. Returns (was this the baseline, new IDs)."""
        new_ids = []
        with self._transaction():
            baseline = not self.has_baseline()
            status = "baseline" if baseline else "pending"
            for note in notes:
                row = asdict(note)
                row["links"] = json.dumps(row["links"], ensure_ascii=False)
                row["delivery_status"] = status
                row["bale_status"] = status if self.bale else "baseline"
                columns = ", ".join(row)
                values = ", ".join(f":{name}" for name in row)
                cursor = self.conn.execute(
                    f"INSERT INTO notifications ({columns}) VALUES ({values}) "
                    "ON CONFLICT(id) DO NOTHING", row)
                if cursor.rowcount:
                    new_ids.append(note.id)
            if baseline:
                self.conn.executemany(
                    "INSERT INTO meta (key, value) VALUES (?, ?)",
                    [("baseline_done", "1"), ("newest_first", "1" if newest_first else "0")])
        return baseline, new_ids

    def forget(self, notification_id: int) -> None:
        """Testing aid: delete one row so the next run finds it again."""
        with self._transaction():
            self.conn.execute("DELETE FROM notifications WHERE id = ?", (notification_id,))
