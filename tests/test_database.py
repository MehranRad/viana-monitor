"""Persistence tests: real pagination and SQLite, fake Viana server."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import requests

from app.api import ApiError, ViannaApi
from app.database import Database
from app.processor import process
from app.sync import sync

BASE = "https://vianna.vru.ac.ir/lms"


def item(number):
    return {"notificationId": number, "operationTypeId": 80, "isRead": False,
            "createDateTime": f"2026-12-01T10:{number:02d}:00",
            "template": f'جلسه سیترا <a href="/citra/1/{number}">جلسه {number}</a> به درس جبر اضافه شد'}


class Server:
    """Stands in for auth and session. Only .get exists, so it cannot be written to."""
    base_url = BASE

    def __init__(self, count):
        self.items = [item(n) for n in range(count, 0, -1)]  # newest first
        self.session, self.requests, self.fail_page, self.total = self, 0, None, None

    def get(self, url, params, **kwargs):
        self.requests += 1
        page, size = params["pageNumber"], params["pageSize"]
        if page == self.fail_page:
            raise requests.ConnectionError("offline")
        body = {"items": self.items[(page - 1) * size:page * size],
                "totalCount": self.total or len(self.items),
                "messageResponse": {"success": True}}
        return type("R", (), {"status_code": 200, "json": lambda _: body})()


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sub" / "test.db"
        self.db = self.open()

    def open(self):
        db = Database(self.path)
        self.addCleanup(db.close)  # runs before the folder cleanup
        return db

    def sync(self, server, db=None):
        return sync(db or self.db, ViannaApi(server, delay=0), BASE)

    def test_first_run_is_a_baseline_with_nothing_pending(self):
        result = self.sync(Server(25))
        self.assertTrue(result.baseline)
        self.assertEqual(self.db.counts(), {"baseline": 25})

    def test_no_duplicates_and_routine_run_uses_one_request(self):
        server = Server(25)
        self.sync(server)
        server.requests = 0
        self.assertEqual(self.sync(server).new_ids, [])
        self.assertEqual((server.requests, self.db.counts()), (1, {"baseline": 25}))

    def test_new_items_across_two_pages_are_pending(self):
        server = Server(25)
        self.sync(server)
        server.items = [item(n) for n in range(40, 25, -1)] + server.items
        self.assertEqual(sorted(self.sync(server).new_ids), list(range(26, 41)))
        self.assertEqual(self.db.counts(), {"baseline": 25, "pending": 15})

    def test_survives_restart_and_keeps_fields(self):
        server = Server(3)
        self.sync(server)
        self.db.close()
        db = self.open()
        self.assertEqual(self.sync(server, db).new_ids, [])
        row, note = db.get(3), process(item(3), BASE)
        for name in ("raw_template", "text", "created_at", "operation_type", "course",
                     "title", "session_number", "course_id", "item_id"):
            self.assertEqual(row[name], getattr(note, name), name)
        self.assertIn(note.links[0], row["links"])

    def test_failed_write_saves_nothing(self):
        good = process(item(1), BASE)
        bad = replace(process(item(2), BASE), text=None)  # violates NOT NULL
        with self.assertRaises(Exception):
            self.db.save([good, bad])
        self.assertEqual(self.db.counts(), {})
        self.assertFalse(self.db.has_baseline())

    def test_network_failure_mid_fetch_saves_nothing(self):
        server = Server(25)
        server.fail_page = 2
        with self.assertRaises(requests.ConnectionError):
            self.sync(server)
        self.assertFalse(self.db.has_baseline())

    def test_incomplete_baseline_is_rejected(self):
        server = Server(5)
        server.total = 6
        with self.assertRaises(ApiError):
            self.sync(server)
        self.assertEqual(self.db.counts(), {})

    def test_unordered_list_is_always_fetched_fully(self):
        server = Server(25)
        server.items.reverse()
        self.sync(server)
        server.items.append(item(30))  # lands on the last page
        self.assertEqual(self.sync(server).new_ids, [30])

    def test_empty_account_then_first_notification_is_new(self):
        server = Server(0)
        self.sync(server)
        server.items = [item(1)]
        self.sync(server)
        self.assertEqual(self.db.counts(), {"pending": 1})

    def test_forgotten_row_is_detected_again(self):
        server = Server(25)
        self.sync(server)
        self.db.forget(25)
        self.assertEqual(self.sync(server).new_ids, [25])


if __name__ == "__main__":
    unittest.main()
