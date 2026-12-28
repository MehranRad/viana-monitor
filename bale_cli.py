import sqlite3
import sys

from app.bale_bot import BaleClient, BaleError
from app.database import latest_notification
from app.delivery import format_bale
from config import load_settings


def main(command: str) -> None:
    settings = load_settings()
    client = BaleClient(settings.bale_token)
    if command == "chat-id":
        chats = {}
        for update in client.call("getUpdates"):
            chat = (update.get("message") or {}).get("chat") or {}
            if chat.get("type") == "private":
                chats[chat["id"]] = chat.get("first_name", "")
        for chat_id, name in chats.items():
            print(f"BALE_CHAT_ID={chat_id}   ({name})")
        if not chats:
            print("No private chat found. Send /start to your bot in Bale, then run again.")
        return
    if not settings.bale_chat_id:
        raise SystemExit("Set BALE_CHAT_ID in .env first.")
    if command == "latest":
        row = latest_notification(settings.db_path)
        if row is None:
            print("No notifications in the database. Nothing was sent.")
            return
        client.send(settings.bale_chat_id, format_bale(row))
        print(f"Sent notification {row['id']} to Bale. The database was not changed.")
        return
    client.call("getMe")
    print("Connection and token: OK")
    client.send(settings.bale_chat_id, "✅ آزمایش بله برای ویانا موفق بود.")
    print("Bale accepted the test message. Check that it arrived.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("chat-id", "test", "latest"):
        raise SystemExit("Usage: python bale_cli.py chat-id | test | latest")
    try:
        main(sys.argv[1])
    except (BaleError, sqlite3.Error) as error:
        raise SystemExit(f"FAILED: {error}")
