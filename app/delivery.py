"""Format pending notifications, send them, and record what was sent."""
import json
import logging
import sqlite3
import time
from contextlib import contextmanager
from html import escape
from pathlib import Path

from app.database import Database
from app.errors import Rejected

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
    if not (row["course"] and row["title"]) and row["text"]:
        lines += ["", safe(row["text"], 2500)]
    links = json.loads(row["links"])[:3]
    if links:
        lines.append("")
        lines += [f'🔗 <a href="{escape(url)}">مشاهده در ویانا</a>' for url in links]
    return "\n".join(lines)


def format_bale(row) -> str:
    lines = ["🔔 اعلان جدید ویانا", ""]
    if row["course"]:
        lines.append(f"📚 درس: {clip(row['course'], 300)}")
    if row["title"]:
        lines.append(f"📌 مورد: {clip(row['title'], 500)}")
    lines.append(f"📝 رویداد: {clip(row['label'], 200)}")
    if row["jalali_date"]:
        lines.append(f"🕒 تاریخ اعلان: {clip(row['jalali_date'], 100)}")
    if not (row["course"] and row["title"]) and row["text"]:
        lines += ["", clip(row["text"], 2500)]
    links = json.loads(row["links"])[:3]
    if links:
        lines.append("")
        lines += [f"🔗 [مشاهده در ویانا]({url})" for url in links]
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


def deliver(db: Database, client, chat_id: str, db_path: Path, delay: float = 1.0,
            provider: str = "telegram", formatter=format_message,
            max_rejects: int | None = None) -> tuple[int, int]:
    sent = rejected = in_a_row = 0
    lock_path = Path(db_path)
    if provider != "telegram":
        lock_path = lock_path.with_name(f"{lock_path.stem}-{provider}.db")
    with send_lock(lock_path) as acquired:
        if not acquired:
            log.warning("Another copy is already sending to %s", provider)
            return sent, rejected
        for row in db.pending(provider):
            try:
                client.send(chat_id, formatter(row))
            except Rejected as error:
                log.error("Notification %s stays pending for %s: %s", row["id"], provider, error)
                rejected += 1
                in_a_row += 1
                if max_rejects and in_a_row >= max_rejects:
                    break
                time.sleep(delay)
                continue
            db.mark_sent(row["id"], provider)
            sent += 1
            in_a_row = 0
            time.sleep(delay)
    return sent, rejected
