"""Format pending notifications, send them, and record what was sent."""
import json
import logging
import sqlite3
import time
from contextlib import contextmanager
from html import escape
from pathlib import Path

from app.database import Database
from app.telegram_bot import MessageRejected, TelegramClient

log = logging.getLogger(__name__)


def clip(text: str, limit: int) -> str:
    """Shorten to Telegram's way of counting length (UTF-16 units)."""
    data = text.encode("utf-16-le")
    if len(data) <= limit * 2:
        return text
    return data[:(limit - 1) * 2].decode("utf-16-le", errors="ignore") + "…"


def format_message(row) -> str:
    """Telegram HTML. Values are clipped first, then escaped, so tags never break."""
    def safe(value: str, limit: int) -> str:
        return escape(clip(value, limit), quote=False)

    lines = ["🔔 <b>اعلان جدید ویانا</b>", ""]
    if row["course"]:
        lines.append(f"📚 درس: {safe(row['course'], 300)}")
    if row["title"]:
        lines.append(f"📌 مورد: {safe(row['title'], 500)}")
    lines.append(f"📝 رویداد: {safe(row['label'], 200)}")
    if row["jalali_date"]:
        lines.append(f"🕒 تاریخ اعلان: {safe(row['jalali_date'], 100)}")
    # Without both fields (unknown wording), include the original sentence
    if not (row["course"] and row["title"]) and row["text"]:
        lines += ["", safe(row["text"], 2500)]
    links = json.loads(row["links"])[:3]
    if links:
        lines.append("")
        lines += [f'🔗 <a href="{escape(url)}">مشاهده در ویانا</a>' for url in links]
    return "\n".join(lines)


@contextmanager
def send_lock(db_path: Path):
    """Only one process may send at a time. Freed automatically if it crashes."""
    conn = sqlite3.connect(Path(db_path).with_suffix(".sendlock.db"),
                           timeout=0, isolation_level=None)
    try:
        try:
            conn.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            yield False
        else:
            yield True
    finally:
        conn.close()


def deliver(db: Database, client: TelegramClient, chat_id: str,
            db_path: Path, delay: float = 1.0) -> tuple[int, int]:
    """Send pending notifications, oldest first. Returns (sent, rejected).

    Raises TelegramError if Telegram is unavailable; unsent rows stay pending.
    """
    sent = rejected = 0
    with send_lock(db_path) as acquired:
        if not acquired:
            log.warning("Another copy is already sending")
            return sent, rejected
        for row in db.pending():  # read inside the lock, so it is up to date
            try:
                client.send(chat_id, format_message(row))
            except MessageRejected as error:
                log.error("Notification %s stays pending: %s", row["id"], error)
                rejected += 1
                continue
            db.mark_sent(row["id"])  # immediately, one row at a time
            sent += 1
            time.sleep(delay)
    return sent, rejected
