"""Settings, read from the .env file next to this module."""
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent
BASE_URL = "https://vianna.vru.ac.ir/lms"


@dataclass(frozen=True)
class Settings:
    username: str
    password: str = field(repr=False)  # never shows up in printed output
    db_path: Path = BASE_DIR / "data" / "viana.db"
    telegram_token: str = field(default="", repr=False)
    telegram_chat_id: str = ""
    telegram_proxy: str = field(default="", repr=False)  # may contain a password
    poll_seconds: int = 300


def load_settings() -> Settings:
    # utf-8-sig also accepts files saved with a BOM by Windows editors
    values = dotenv_values(BASE_DIR / ".env", encoding="utf-8-sig", interpolate=False)
    username = (values.get("VIANA_USERNAME") or "").strip()
    password = values.get("VIANA_PASSWORD") or ""
    if not username or not password:
        raise SystemExit("Set VIANA_USERNAME and VIANA_PASSWORD in the .env file.")
    # A relative path is relative to the project folder, not to where you run from
    db_path = BASE_DIR / ((values.get("VIANA_DB_PATH") or "").strip() or "data/viana.db")
    telegram = [(values.get(f"TELEGRAM_{name}") or "").strip()
                for name in ("BOT_TOKEN", "CHAT_ID", "PROXY")]
    interval = (values.get("POLL_INTERVAL_SECONDS") or "").strip() or "300"
    if not interval.isdigit():
        raise SystemExit("POLL_INTERVAL_SECONDS must be a whole number of seconds.")
    # At least one minute, to be gentle with the university server
    return Settings(username, password, db_path, *telegram, max(60, int(interval)))
