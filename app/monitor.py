"""The continuous loop: check Viana, send what is pending, wait, repeat."""
import logging
import time

import requests

from app.api import ApiError, ViannaApi
from app.auth import AuthError
from app.delivery import deliver, format_bale, format_message
from app.sync import sync
from app.errors import ProviderError

log = logging.getLogger(__name__)
AUTH_ALERT = ("⚠️ ورود به ویانا ناموفق بود و بررسی اعلان‌ها متوقف شد. "
              "لاگ برنامه را ببینید، مشکل را رفع کنید و برنامه را دوباره اجرا کنید.")


class Monitor:
    def __init__(self, db, api: ViannaApi, telegram, chat_id: str, db_path, base_url: str,
                 bale=None, bale_chat_id: str = ""):
        self.db, self.api, self.telegram = db, api, telegram
        self.chat_id, self.db_path, self.base_url = chat_id, db_path, base_url
        self.channels = [("Telegram", telegram, chat_id, format_message, None)]
        if bale:
            self.channels.append(("Bale", bale, bale_chat_id, format_bale, 3))
        self.logged_in = self.blocked = False
        self.alerted = set()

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
            self.blocked = True
            log.error("Viana checks stopped until restart: %s", error)
        except (ApiError, requests.RequestException) as error:
            log.warning("Viana unavailable, will retry: %s: %s", type(error).__name__, error)
        except Exception:
            log.exception("Unexpected error while checking Viana")

    def send_pending(self) -> None:
        for name, client, chat_id, formatter, max_rejects in self.channels:
            if self.blocked and name not in self.alerted:
                try:
                    client.send(chat_id, AUTH_ALERT)
                    self.alerted.add(name)
                except ProviderError as error:
                    log.warning("%s alert not sent: %s", name, error)
                except Exception:
                    log.exception("Unexpected error while alerting %s", name)
            try:
                sent, rejected = deliver(
                    self.db, client, chat_id, self.db_path, provider=name.lower(),
                    formatter=formatter, max_rejects=max_rejects)
                if sent or rejected:
                    log.info("%s: %s sent, %s rejected", name, sent, rejected)
            except ProviderError as error:
                log.warning("%s unavailable, messages stay pending: %s", name, error)
            except Exception:
                log.exception("Unexpected error while sending to %s", name)

    def run(self, interval: int, stop_file) -> None:
        while not stop_file.exists():
            self.check_viana()
            self.send_pending()
            for _ in range(interval):
                if stop_file.exists():
                    break
                time.sleep(1)
