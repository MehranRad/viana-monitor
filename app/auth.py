"""Viana login and the authenticated HTTP session."""
from urllib.parse import urlsplit

import requests

TIMEOUT = 30  # seconds


class AuthError(Exception):
    """Login was rejected, or needs something only a human can do."""


class ViannaAuth:
    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url
        self._username = username
        self._password = password
        self.session = requests.Session()
        self.session.trust_env = False  # go to Viana directly, ignore system proxy
        self.cookie_source = None  # "server" or "manual", known after login

    def login(self) -> None:
        self.session.cookies.clear()
        response = self.session.post(
            f"{self.base_url}/api/Account/Login",
            json={"username": self._username, "password": self._password, "otpcode": None},
            timeout=TIMEOUT,
        )
        if response.status_code >= 500:
            response.raise_for_status()  # server trouble, not a wrong password
        try:
            data = response.json()
            message_info = data.get("messageResponse") or {}
        except (ValueError, AttributeError):
            raise AuthError(f"Login did not return the expected JSON (HTTP {response.status_code}).")

        token = data.get("token")
        if not message_info.get("success") or not token:
            message = message_info.get("message") or "no message from server"
            raise AuthError(
                f"Login failed (HTTP {response.status_code}): {message}\n"
                "If Viana asks for an OTP or CAPTCHA, log in with your browser. "
                "This program will not try to get around it."
            )

        if any(c.name == "Token" for c in self.session.cookies):
            self.cookie_source = "server"
        else:
            self._set_token_cookie(token)
            self.cookie_source = "manual"

    def _set_token_cookie(self, token: str) -> None:
        for cookie in list(self.session.cookies):
            if cookie.name == "Token":
                self.session.cookies.clear(cookie.domain, cookie.path, cookie.name)
        host = urlsplit(self.base_url).hostname
        self.session.cookies.set("Token", token, domain=host, path="/")
