"""Run one sync. Sends nothing anywhere and only reads from Viana.

--forget-latest  (test only) remove the top page-1 notification from the local database first
"""
import logging
import sqlite3
import sys

import requests

from app.api import ApiError, ViannaApi
from app.auth import AuthError, ViannaAuth
from app.database import Database
from app.sync import sync
from config import BASE_URL, load_settings


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    settings = load_settings()
    db = Database(settings.db_path, bale=settings.bale_enabled)
    try:
        auth = ViannaAuth(BASE_URL, settings.username, settings.password)
        auth.login()
        api = ViannaApi(auth)
        if "--forget-latest" in sys.argv and db.has_baseline():
            latest = api.fetch_page(1)["items"][0]["notificationId"]
            db.forget(latest)
            print(f"Removed from local database: {latest}")
        result = sync(db, api, BASE_URL)
        print(f"Mode: {'BASELINE' if result.baseline else 'UPDATE'}")
        print(f"Fetched: {result.fetched} (pages: {result.pages})")
        print(f"New rows saved: {len(result.new_ids)}")
        print(f"Telegram totals: {db.counts()}")
        print(f"Bale totals: {db.counts('bale')}")
        print(f"Newest-first order: {'yes' if db.get_meta('newest_first') == '1' else 'no'}")
        print(f"Database file: {settings.db_path}")
    finally:
        db.close()


if __name__ == "__main__":
    try:
        main()
    except (AuthError, ApiError, requests.RequestException, sqlite3.Error) as error:
        raise SystemExit(f"SYNC FAILED: {type(error).__name__}: {error}")
