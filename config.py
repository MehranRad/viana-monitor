"""Settings, read from the .env file next to this module."""
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent
BASE_URL = "https://vianna.vru.ac.ir/lms"


@dataclass(frozen=True)
class Settings:
    username: str
    password: str = field(repr=False)
    db_path: Path = BASE_DIR / "data" / "viana.db"
    telegram_token: str = field(default="", repr=False)
    telegram_chat_id: str = ""
    telegram_proxy: str = field(default="", repr=False)
    poll_seconds: int = 300
    bale_enabled: bool = False
    bale_token: str = field(default="", repr=False)
    bale_chat_id: str = ""


def load_settings() -> Settings:
    values = dotenv_values(BASE_DIR / ".env", encoding="utf-8-sig", interpolate=False)
    username = (values.get("VIANA_USERNAME") or "").strip()
    password = values.get("VIANA_PASSWORD") or ""
    if not username or not password:
        raise SystemExit("Set VIANA_USERNAME and VIANA_PASSWORD in the .env file.")
    db_path = BASE_DIR / ((values.get("VIANA_DB_PATH") or "").strip() or "data/viana.db")
    telegram = [(values.get(f"TELEGRAM_{name}") or "").strip()
                for name in ("BOT_TOKEN", "CHAT_ID", "PROXY")]
    interval = (values.get("POLL_INTERVAL_SECONDS") or "").strip() or "300"
    if not interval.isdigit():
        raise SystemExit("POLL_INTERVAL_SECONDS must be a whole number of seconds.")
    enabled = (values.get("BALE_ENABLED") or "").strip().lower() in ("true", "1", "yes")
    token, chat = ((values.get(name) or "").strip()
                   for name in ("BALE_BOT_TOKEN", "BALE_CHAT_ID"))
    return Settings(username, password, db_path, *telegram, max(60, int(interval)),
                    enabled, token, chat)
