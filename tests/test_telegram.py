"""Delivery tests with a temporary database and a fake Telegram (no network)."""
import tempfile
import unittest
from pathlib import Path

import requests

from app.database import Database
from app.delivery import deliver, format_message, send_lock
from app.processor import process
from app.telegram_bot import TelegramClient, TelegramError

BASE = "https://vianna.vru.ac.ir/lms"
TOKEN = "123456:FAKE-SECRET"


def note(number, title=None, operation=80):
    title = title or f"جلسه {number}"
    return process({"notificationId": number, "operationTypeId": operation,
                    "createDateTime": f"2026-12-01T10:{number:02d}:00",
                    "template": f'جلسه سیترا <a href="/citra/1/{number}">{title}</a>'
                                ' به درس جبر اضافه شد'}, BASE)


class FakeTelegram:
    """Each send takes the next outcome: None = success, dict = API error, or raises."""
    def __init__(self, *outcomes):
        self.outcomes, self.texts = list(outcomes), []

    def post(self, url, json, **kwargs):
        outcome = self.outcomes.pop(0) if self.outcomes else None
        if isinstance(outcome, Exception):
            raise outcome
        if outcome is None:
            self.texts.append(json["text"])
        body = outcome or {"ok": True, "result": {}}
        return type("R", (), {"json": lambda _: body})()


class TelegramTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.db = Database(self.path)
        self.addCleanup(self.db.close)
        self.db.save([note(1)])                     # baseline
        self.db.save([note(2), note(3)])            # pending

    def deliver(self, fake):
        client = TelegramClient(TOKEN, session=fake)
        return deliver(self.db, client, "42", self.path, delay=0)

    def test_success_marks_sent_and_never_resends(self):
        fake = FakeTelegram()
        self.assertEqual(self.deliver(fake), (2, 0))
        self.assertEqual(self.deliver(fake), (0, 0))
        self.assertEqual(len(fake.texts), 2)        # baseline was not sent
        self.assertEqual(self.db.counts(), {"baseline": 1, "sent": 2})

    def test_unreachable_keeps_pending_hides_token_then_retries(self):
        error = requests.ConnectionError(f"url: /bot{TOKEN}/sendMessage")
        with self.assertRaises(TelegramError) as caught:
            self.deliver(FakeTelegram(error))
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertEqual(self.db.counts()["pending"], 2)
        self.assertEqual(self.deliver(FakeTelegram()), (2, 0))

    def test_failure_midway_keeps_only_the_unsent_one(self):
        limit = {"ok": False, "error_code": 429, "parameters": {"retry_after": 9}}
        with self.assertRaises(TelegramError):
            self.deliver(FakeTelegram(None, limit))
        self.assertEqual([r["id"] for r in self.db.pending()], [3])

    def test_one_rejected_message_does_not_block_the_rest(self):
        bad = {"ok": False, "error_code": 400, "description": "Bad Request: bad entity"}
        with self.assertLogs("app.delivery", "ERROR"):
            self.assertEqual(self.deliver(FakeTelegram(bad)), (1, 1))
        self.assertEqual([r["id"] for r in self.db.pending()], [2])

    def test_second_sender_is_blocked(self):
        fake = FakeTelegram()
        with send_lock(self.path), self.assertLogs("app.delivery", "WARNING"):
            self.assertEqual(self.deliver(fake), (0, 0))
        self.assertEqual(fake.texts, [])

    def test_message_format_and_escaping(self):
        text = format_message(self.db.get(2))
        for part in ("درس: جبر", "مورد: جلسه 2", "➕ جلسه سیترا اضافه شد",
                     "۱۴۰۵/", f'href="{BASE}/citra/1/2"'):
            self.assertIn(part, text)
        self.db.save([note(4, title="a &lt; b &amp; c")])
        self.assertIn("a &lt; b &amp; c", format_message(self.db.get(4)))

    def test_unknown_type_and_very_long_text_fit_the_limit(self):
        self.db.save([note(5, title="😀" * 5000, operation=999), note(6, operation=999)])
        for number in (5, 6):
            text = format_message(self.db.get(number))
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)
            self.assertIn("به درس جبر"if number == 6 else "…", text)
            self.assertIn("</a>", text)


if __name__ == "__main__":
    unittest.main()
