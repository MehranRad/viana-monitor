import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

import bale_cli
from app.api import ViannaApi
from app.bale_bot import BaleClient, BaleError
from app.database import SCHEMA, Database
from app.monitor import Monitor
from app.telegram_bot import TelegramClient
from app.processor import process
from config import Settings, load_settings
from tests.test_database import BASE, Server, item

TOKEN = "123:BALE-SECRET"
OK = {"ok": True, "result": {}}


class Web:
    def __init__(self):
        self.online, self.body, self.calls = True, OK, []

    def post(self, url, json=None, **kwargs):
        if not self.online:
            raise requests.ConnectionError(url)
        self.calls.append((url, json))
        body = self.body
        return type("R", (), {"status_code": 200, "json": lambda _: body})()


class BaleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "viana.db"
        patch = mock.patch("time.sleep")
        patch.start()
        self.addCleanup(patch.stop)
        self.server, self.telegram, self.bale = Server(2), Web(), Web()
        self.server.login = lambda: None

    def monitor(self, enabled=True):
        db = Database(self.path, bale=enabled)
        self.addCleanup(db.close)
        client = BaleClient(TOKEN, session=self.bale) if enabled else None
        return Monitor(db, ViannaApi(self.server, delay=0),
                       TelegramClient("1:t", session=self.telegram), "1", self.path, BASE,
                       client, "99")

    def cycle(self, monitor):
        monitor.check_viana()
        monitor.send_pending()

    def started(self, enabled=True):
        monitor = self.monitor(enabled)
        self.cycle(monitor)
        self.server.items.insert(0, item(3))
        return monitor

    def sent(self):
        return len(self.telegram.calls), len(self.bale.calls)

    def test_both_succeed_once_even_after_restart(self):
        monitor = self.started()
        self.cycle(monitor)
        self.cycle(monitor)
        self.cycle(self.monitor())
        self.assertEqual(self.sent(), (1, 1))
        url, data = self.bale.calls[0]
        self.assertEqual(url, f"https://tapi.bale.ai/bot{TOKEN}/sendMessage")
        self.assertEqual((set(data), data["chat_id"]), ({"chat_id", "text"}, "99"))
        self.assertIn(f"({BASE}/citra/1/3)", data["text"])
        self.assertNotIn("<b>", data["text"])

    def test_each_provider_fails_and_retries_independently(self):
        for down_name in ("bale", "telegram"):
            with self.subTest(down=down_name):
                self.setUp()
                monitor = self.started()
                down = getattr(self, down_name)
                down.online = False
                with self.assertLogs("app.monitor", "WARNING") as logs:
                    self.cycle(monitor)
                self.assertNotIn(TOKEN, str(logs.output))
                self.assertEqual(sum(self.sent()), 1)
                self.assertEqual(len(down.calls), 0)
                down.online = True
                self.cycle(monitor)
                self.cycle(monitor)
                self.assertEqual(self.sent(), (1, 1))

    def test_api_errors_keep_pending_and_hide_the_token(self):
        monitor = self.started()
        for code, logger in ((400, "app.delivery"), (401, "app.monitor")):
            self.bale.body = {"ok": False, "error_code": code, "description": f"bad {TOKEN}"}
            with self.assertLogs(logger) as logs:
                self.cycle(monitor)
            self.assertNotIn(TOKEN, str(logs.output))
            self.assertEqual([r["id"] for r in monitor.db.pending("bale")], [3])
        self.assertEqual(monitor.db.pending(), [])
        self.bale.online = False
        with self.assertRaises(BaleError) as caught:
            BaleClient(TOKEN, session=self.bale).send("1", "x")
        self.assertNotIn(TOKEN, str(caught.exception))

    def test_disabled_bale_sends_telegram_only_and_queues_nothing(self):
        monitor = self.started(enabled=False)
        self.cycle(monitor)
        self.assertEqual(self.sent(), (1, 0))
        self.assertEqual(monitor.db.pending("bale"), [])

    def test_auth_alert_failure_does_not_block_delivery(self):
        monitor = self.started()
        monitor.check_viana()
        monitor.blocked = True
        self.telegram.online = False
        with self.assertLogs("app.monitor", "WARNING"):
            monitor.send_pending()
        self.assertEqual(len(self.bale.calls), 2)

    def old_database(self, eitaa):
        conn = sqlite3.connect(self.path)
        conn.executescript(SCHEMA)
        if eitaa:
            conn.execute(
                "ALTER TABLE notifications ADD COLUMN eitaa_status TEXT NOT NULL "
                "DEFAULT 'baseline' CHECK (eitaa_status IN ('baseline', 'pending', 'sent'))")
        for number, status in ((1, "baseline"), (2, "sent"), (3, "pending")):
            conn.execute(
                "INSERT INTO notifications (id, category, event, label, text, raw_template,"
                " links, created_at, jalali_date, delivery_status)"
                " VALUES (?, 'a', 'b', 'c', 'd', 'e', '[]', 'f', 'g', ?)", (number, status))
        conn.commit()
        conn.close()

    def test_migration_keeps_history_with_and_without_eitaa_column(self):
        for eitaa in (False, True):
            with self.subTest(eitaa=eitaa):
                self.setUp()
                self.old_database(eitaa)
                for _ in range(2):
                    db = Database(self.path, bale=True)
                    rows = [(db.get(n)["delivery_status"], db.get(n)["bale_status"],
                             db.get(n)["text"]) for n in (1, 2, 3)]
                    columns = db.get(1).keys()
                    db.close()
                    self.assertEqual(rows, [("baseline", "baseline", "d"),
                                            ("sent", "baseline", "d"),
                                            ("pending", "pending", "d")])
                    self.assertNotIn("eitaa_status", columns)
                self.assertTrue(self.path.with_name("viana.db.before-bale.db").exists())

    def run_latest(self):
        settings = Settings("u", "p", self.path, bale_token=TOKEN, bale_chat_id="99")
        client = BaleClient(TOKEN, session=self.bale)
        with mock.patch("bale_cli.load_settings", return_value=settings), \
                mock.patch("bale_cli.BaleClient", return_value=client), \
                mock.patch("builtins.print"):
            bale_cli.main("latest")

    def test_latest_sends_newest_and_changes_nothing(self):
        db = Database(self.path, bale=True)
        db.save([process(item(1), BASE)])
        db.save([process(item(3), BASE), process(item(2), BASE)])
        db.close()
        before = self.path.read_bytes()
        self.run_latest()
        self.run_latest()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual((len(self.bale.calls), len(self.telegram.calls)), (2, 0))
        self.assertIn("/citra/1/3", self.bale.calls[0][1]["text"])

    def test_latest_leaves_an_old_database_unmigrated(self):
        self.old_database(eitaa=False)
        before = self.path.read_bytes()
        self.run_latest()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(self.bale.calls), 1)

    def test_latest_with_missing_or_empty_database_sends_nothing(self):
        self.run_latest()
        self.assertFalse(self.path.exists())
        Database(self.path).close()
        self.run_latest()
        self.assertEqual(self.bale.calls, [])

    def test_settings_default_to_disabled_and_hide_the_token(self):
        base = {"VIANA_USERNAME": "u", "VIANA_PASSWORD": "p"}
        with mock.patch("config.dotenv_values", return_value=base):
            self.assertFalse(load_settings().bale_enabled)
        with mock.patch("config.dotenv_values", return_value={
                **base, "BALE_ENABLED": "true", "BALE_BOT_TOKEN": TOKEN}):
            settings = load_settings()
        self.assertTrue(settings.bale_enabled)
        self.assertNotIn(TOKEN, repr(settings))


if __name__ == "__main__":
    unittest.main()
