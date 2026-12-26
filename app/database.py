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


class Database:
    def __init__(self, path: Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: we start and end transactions ourselves
        self.conn = sqlite3.connect(path, timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def _transaction(self):
        """All writes inside succeed together, or none of them do."""
        self.conn.execute("BEGIN IMMEDIATE")  # also blocks a second running copy
        try:
            yield
            self.conn.execute("COMMIT")
        except BaseException:  # includes Ctrl+C
            self.conn.execute("ROLLBACK")
            raise

    def get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def has_baseline(self) -> bool:
        # A flag, not "is the table empty": an account may start with no notifications
        return self.get_meta("baseline_done") == "1"

    def get(self, notification_id: int) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM notifications WHERE id = ?", (notification_id,)).fetchone()

    def counts(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT delivery_status, COUNT(*) FROM notifications GROUP BY delivery_status")
        return {status: count for status, count in rows}

    def pending(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM notifications WHERE delivery_status = 'pending' "
            "ORDER BY created_at, id").fetchall()

    def mark_sent(self, notification_id: int) -> None:
        with self._transaction():
            self.conn.execute(
                "UPDATE notifications SET delivery_status = 'sent' "
                "WHERE id = ? AND delivery_status = 'pending'", (notification_id,))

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
                columns = ", ".join(row)
                values = ", ".join(f":{name}" for name in row)
                # Column names come from our own dataclass, values are parameters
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
