from app.database import Database
from config import load_settings


def main() -> None:
    settings = load_settings()
    if not settings.db_path.exists():
        raise SystemExit(f"No database at {settings.db_path}. Nothing was created.")
    db = Database(settings.db_path, bale=settings.bale_enabled)
    try:
        print(f"Database: {settings.db_path}")
        print(f"Telegram: {db.counts()}")
        print(f"Bale: {db.counts('bale')}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
