"""The continuous loop: check Viana, send what is pending, wait, repeat."""
import logging
import time

import requests

from app.api import ApiError, ViannaApi
from app.auth import AuthError
from app.delivery import deliver
from app.sync import sync
from app.telegram_bot import TelegramError

log = logging.getLogger(__name__)
AUTH_ALERT = ("⚠️ ورود به ویانا ناموفق بود و بررسی اعلان‌ها متوقف شد. "
              "لاگ برنامه را ببینید، مشکل را رفع کنید و برنامه را دوباره اجرا کنید.")


class Monitor:
    def __init__(self, db, api: ViannaApi, telegram, chat_id: str, db_path, base_url: str):
        self.db, self.api, self.telegram = db, api, telegram
        self.chat_id, self.db_path, self.base_url = chat_id, db_path, base_url
        self.logged_in = self.blocked = self.alerted = False

    def check_viana(self) -> None:
        if self.blocked:
            return
        try:
            if not self.logged_in:
                self.api._relogin()
                self.logged_in = True
            result = sync(self.db, self.api, self.base_url)
            log.info("Viana checked: %s new%s", len(result.new_ids),
                     " (baseline, not sent)" if result.baseline else "")
        except AuthError as error:
            self.blocked = True  # never keep retrying a rejected login
            log.error("Viana checks stopped until restart: %s", error)
        except (ApiError, requests.RequestException) as error:
            log.warning("Viana unavailable, will retry: %s: %s", type(error).__name__, error)
        except Exception:
            log.exception("Unexpected error while checking Viana")

    def send_pending(self) -> None:
        try:
            if self.blocked and not self.alerted:
                self.telegram.send(self.chat_id, AUTH_ALERT)
                self.alerted = True
            sent, rejected = deliver(self.db, self.telegram, self.chat_id, self.db_path)
            if sent or rejected:
                log.info("Telegram: %s sent, %s rejected", sent, rejected)
        except TelegramError as error:
            log.warning("Telegram unavailable, messages stay pending: %s", error)
        except Exception:
            log.exception("Unexpected error while sending")

    def run(self, interval: int, stop_file) -> None:
        while not stop_file.exists():
            self.check_viana()
            self.send_pending()
            for _ in range(interval):
                if stop_file.exists():
                    break
                time.sleep(1)
