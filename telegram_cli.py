"""Telegram setup and sending.

  chat-id   show your chat ID (send /start to the bot first)
  test      send a fixed test message (no database)
  preview   write pending messages to a file; sends nothing
  send      send pending notifications after you confirm
"""
import logging
import sqlite3
import sys

from app.database import Database
from app.delivery import deliver, format_message
from app.telegram_bot import TelegramClient, TelegramError
from config import load_settings


def main(command: str) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    settings = load_settings()

    if command == "chat-id":
        updates = TelegramClient(settings.telegram_token, settings.telegram_proxy).call("getUpdates")
        chats = {u["message"]["chat"]["id"]: u["message"]["chat"].get("first_name", "")
                 for u in updates
                 if u.get("message", {}).get("chat", {}).get("type") == "private"}
        for chat_id, name in chats.items():
            print(f"TELEGRAM_CHAT_ID='{chat_id}'   ({name})")
        if not chats:
            print("No private chat found. Send /start to your bot, then run this again.")
        return

    if command in ("test", "send") and not settings.telegram_chat_id:
        raise SystemExit("Set TELEGRAM_CHAT_ID in .env first.")

    if command == "test":
        client = TelegramClient(settings.telegram_token, settings.telegram_proxy)
        client.send(settings.telegram_chat_id, "✅ آزمایش ربات ویانا موفق بود.")
        print("Test message sent.")
        return

    db = Database(settings.db_path, bale=settings.bale_enabled)
    try:
        rows = db.pending()
        print(f"Pending: {len(rows)}   Totals: {db.counts()}")
        if command == "preview":
            path = settings.db_path.parent / "preview.txt"
            path.write_text("\n\n----------\n\n".join(map(format_message, rows)),
                            encoding="utf-8-sig")
            print(f"Nothing was sent. Preview: {path}")
        elif rows and input(f"Type SEND to send {len(rows)} message(s): ") == "SEND":
            client = TelegramClient(settings.telegram_token, settings.telegram_proxy)
            sent, rejected = deliver(db, client, settings.telegram_chat_id, settings.db_path)
            print(f"Sent: {sent}   Rejected: {rejected}   Totals: {db.counts()}")
        else:
            print("Nothing was sent.")
    finally:
        db.close()


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command not in ("chat-id", "test", "preview", "send"):
        raise SystemExit(__doc__)
    try:
        main(command)
    except (TelegramError, sqlite3.Error) as error:
        raise SystemExit(f"FAILED: {error}")
