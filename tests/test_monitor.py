import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.auth import AuthError
from app.database import Database
from app.monitor import Monitor
from app.telegram_bot import TelegramError
from tests.test_database import BASE, Server, item
from app.api import ViannaApi


class Telegram:
    def __init__(self):
        self.online, self.sent = True, []

    def send(self, chat_id, text):
        if not self.online:
            raise TelegramError("offline")
        self.sent.append(text)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "m.db"
        db = Database(path)
        self.addCleanup(db.close)
        self.server, self.telegram, self.logins = Server(3), Telegram(), 0
        self.server.login = lambda: None
        self.monitor = Monitor(db, ViannaApi(self.server, delay=0), self.telegram, "1", path, BASE)
        patch = mock.patch("time.sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def cycle(self):
        self.monitor.check_viana()
        self.monitor.send_pending()

    def test_retries_when_telegram_returns_and_never_resends(self):
        self.cycle()                                     # baseline
        self.server.items.insert(0, item(4))
        self.telegram.online = False
        with self.assertLogs("app.monitor", "WARNING"):
            self.cycle()
        self.telegram.online = True
        self.cycle()
        self.cycle()
        self.assertEqual(len(self.telegram.sent), 1)

    def test_viana_down_still_sends_pending(self):
        self.cycle()
        self.server.items.insert(0, item(4))
        self.monitor.check_viana()
        self.server.fail_page = 1
        with self.assertLogs("app.monitor", "WARNING"):
            self.cycle()
        self.assertEqual(len(self.telegram.sent), 1)

    def test_rejected_login_alerts_once_and_stops_trying(self):
        def reject():
            self.logins += 1
            raise AuthError("wrong password")
        self.server.login = reject
        with self.assertLogs("app.monitor", "ERROR"):
            self.cycle()
        self.cycle()
        self.assertEqual((self.logins, len(self.telegram.sent)), (1, 1))


if __name__ == "__main__":
    unittest.main()
