"""Session expiry and re-login, with a fake server session (no network)."""
import unittest

from app.api import ApiError, SessionError, ViannaApi
from app.auth import AuthError
from app.processor import process

OK = {"items": [], "messageResponse": {"success": True}}
LOGGED_OUT = {"messageResponse": {"success": False, "message": "شما از سامانه خارج شده اید"}}
OTHER = {"messageResponse": {"success": False, "message": "خطای داخلی"}}


class Response:
    def __init__(self, body, status=200):
        self.status_code, self.body = status, body

    def json(self):
        if self.body is None:
            raise ValueError("not JSON")
        return self.body


class Auth:
    base_url = "https://example.invalid/lms"

    def __init__(self, replies, login_error=None):
        self.replies, self.login_error, self.logins = list(replies), login_error, 0
        self.session = self  # only .get exists, so any write request would fail

    def get(self, url, **kwargs):
        return self.replies.pop(0)

    def login(self):
        self.logins += 1
        if self.login_error:
            raise self.login_error


class SessionTests(unittest.TestCase):
    def test_logged_out_json_logs_in_once_and_recovers(self):
        for first in (Response(LOGGED_OUT), Response(None, 401), Response(None)):
            auth = Auth([first, Response(OK)])
            self.assertEqual(ViannaApi(auth).fetch_page(1), OK)
            self.assertEqual(auth.logins, 1)

    def test_still_logged_out_stops_after_one_login(self):
        auth = Auth([Response(LOGGED_OUT)] * 2)
        with self.assertRaises(SessionError):
            ViannaApi(auth).fetch_page(1)
        self.assertEqual(auth.logins, 1)

    def test_rejected_login_is_never_repeated(self):
        auth = Auth([Response(LOGGED_OUT)] * 2, login_error=AuthError("wrong password"))
        api = ViannaApi(auth)
        for _ in range(2):
            with self.assertRaises(AuthError):
                api.fetch_page(1)
        self.assertEqual(auth.logins, 1)

    def test_other_api_errors_do_not_log_in(self):
        auth = Auth([Response(OTHER)])
        with self.assertRaises(ApiError):
            ViannaApi(auth).fetch_page(1)
        self.assertEqual(auth.logins, 0)

    def test_all_observed_types_are_preserved(self):
        for kind in (81, 80, 6, 82, 30, 18, 73, 20, 62, 8, 19, 32):
            note = process({"notificationId": 1, "operationTypeId": kind}, Auth.base_url)
            self.assertEqual(note.operation_type, kind)
            self.assertNotEqual(note.category, "unknown")


if __name__ == "__main__":
    unittest.main()
