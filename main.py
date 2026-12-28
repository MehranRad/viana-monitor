"""Run the monitor until stop.cmd (or Ctrl+C)."""
import logging
import sys
from logging.handlers import RotatingFileHandler

from app.api import ViannaApi
from app.auth import ViannaAuth
from app.database import Database
from app.delivery import send_lock
from app.bale_bot import BaleClient
from app.monitor import Monitor
from app.telegram_bot import TelegramClient
from config import BASE_DIR, BASE_URL, load_settings

STOP_FILE = BASE_DIR / "data" / "stop.flag"
log = logging.getLogger("viana")


class Redact(logging.Formatter):
    """Last line of defence: hide secrets if one ever reaches a log message."""
    secrets: tuple[str, ...] = ()

    def format(self, record):
        text = super().format(record)
        for secret in self.secrets:
            text = text.replace(secret, "***")
        return text


def setup_logging() -> Redact:
    (BASE_DIR / "logs").mkdir(exist_ok=True)
    formatter = Redact("%(asctime)s %(levelname)s %(message)s")
    handlers = [RotatingFileHandler(BASE_DIR / "logs" / "viana.log",
                                    maxBytes=1_000_000, backupCount=3, encoding="utf-8")]
    if sys.stderr:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(formatter)
    logging.basicConfig(level=logging.INFO, handlers=handlers)
    logging.getLogger("urllib3").setLevel(logging.ERROR)
    return formatter


def main() -> None:
    formatter = setup_logging()
    try:
        settings = load_settings()
        formatter.secrets = tuple(s for s in (settings.password, settings.telegram_token,
                                              settings.telegram_proxy,
                                              settings.bale_token) if s)
        if not (settings.telegram_token and settings.telegram_chat_id):
            raise SystemExit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env")
        STOP_FILE.parent.mkdir(exist_ok=True)
        with send_lock(STOP_FILE.with_name("monitor.x")) as only_copy:
            if not only_copy:
                log.warning("The monitor is already running")
                return
            STOP_FILE.unlink(missing_ok=True)
            db = Database(settings.db_path, bale=settings.bale_enabled)
            auth = ViannaAuth(BASE_URL, settings.username, settings.password)
            telegram = TelegramClient(settings.telegram_token, settings.telegram_proxy)
            bale = None
            if settings.bale_enabled:
                if settings.bale_token and settings.bale_chat_id:
                    bale = BaleClient(settings.bale_token)
                else:
                    log.warning("Bale is enabled but not fully configured. "
                                "Its messages wait as pending.")
            monitor = Monitor(db, ViannaApi(auth), telegram, settings.telegram_chat_id,
                              settings.db_path, BASE_URL,
                              bale, settings.bale_chat_id)
            log.info("Monitor started, checking every %s seconds", settings.poll_seconds)
            try:
                monitor.run(settings.poll_seconds, STOP_FILE)
            finally:
                db.close()
                STOP_FILE.unlink(missing_ok=True)
                log.info("Monitor stopped")
    except KeyboardInterrupt:
        pass
    except SystemExit as error:
        log.error("%s", error)
    except Exception:
        log.exception("Monitor crashed")


if __name__ == "__main__":
    main()
