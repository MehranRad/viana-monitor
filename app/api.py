"""Viana notification API: paging, retries and re-login."""
import logging
import time

import requests

from app.auth import TIMEOUT, AuthError, ViannaAuth

log = logging.getLogger(__name__)
MAX_PAGES = 200  # safety stop against endless loops
# Viana reports an expired session as HTTP 200 JSON carrying this message
LOGGED_OUT = "از سامانه خارج شده"


def is_logged_out(message: str) -> bool:
    # tolerate Arabic letter forms and half-spaces
    text = (message or "").translate(str.maketrans("يك\u200c", "یک "))
    return LOGGED_OUT in text


class ApiError(Exception):
    """The API answered, but not with usable data."""


class SessionError(ApiError):
    """Still logged out right after a fresh login."""


class ViannaApi:
    def __init__(self, auth: ViannaAuth, delay: float = 1.0):
        self.auth = auth
        self.delay = delay  # pause between requests, to be gentle with the server
        self.relogins = 0
        self._login_rejected = None

    def _relogin(self) -> None:
        # A rejected login is remembered: retrying could lock the account
        if self._login_rejected:
            raise self._login_rejected
        try:
            self.auth.login()
        except AuthError as error:
            self._login_rejected = error
            raise
        self.relogins += 1

    def _get(self, params: dict) -> requests.Response:
        """GET with up to 3 attempts for temporary network or server errors."""
        url = f"{self.auth.base_url}/api/Notification/FetchNotification"
        for attempt in range(1, 4):
            try:
                response = self.auth.session.get(
                    url, params=params, timeout=TIMEOUT, allow_redirects=False)
                if response.status_code < 500:
                    return response
                response.raise_for_status()
            except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as error:
                if attempt == 3:
                    raise
                log.warning("Attempt %s failed (%s), retrying", attempt, type(error).__name__)
                time.sleep(self.delay * 2 * attempt)

    def fetch_page(self, page: int, size: int = 10) -> dict:
        params = {"pageSize": size, "pageNumber": page}
        for attempt in (1, 2):  # at most one re-login per request
            response = self._get(params)
            data, message = None, ""
            if response.status_code == 200:
                try:
                    data = response.json()
                except ValueError:
                    pass  # probably an HTML login page
            if isinstance(data, dict):
                status = data.get("messageResponse") or {}
                if status.get("success") and isinstance(data.get("items"), list):
                    return data
                message = status.get("message")
                problem = f"API reported failure: {message}"
            else:
                problem = f"HTTP {response.status_code}, no JSON"
            expired = (response.status_code in (301, 302, 401, 403)
                       or (response.status_code == 200 and data is None)
                       or is_logged_out(message))
            if not expired:
                raise ApiError(problem)
            if attempt == 2:
                raise SessionError(f"Still logged out after a new login: {problem}")
            log.warning("Session rejected (%s), logging in again", problem)
            self._relogin()

    def fetch_all(self, size: int = 10, stop_when=None) -> tuple[list[dict], dict]:
        """Return every notification once, plus the first page's metadata.

        pageCount is not trusted: we stop on totalCount, or when a page adds nothing.
        stop_when(items) can end paging early.
        """
        found: dict[int, dict] = {}
        first = self.fetch_page(1, size)
        data, page, skipped = first, 1, 0
        while True:
            before = len(found)
            for item in data["items"]:
                if isinstance(item.get("notificationId"), int):
                    found.setdefault(item["notificationId"], item)
                else:
                    skipped += 1
            total = first.get("totalCount")
            if len(found) == before or (total is not None and len(found) >= total):
                break
            if stop_when and stop_when(data["items"]):
                break
            if page >= MAX_PAGES:
                raise ApiError("Too many pages, stopping.")
            page += 1
            time.sleep(self.delay)
            data = self.fetch_page(page, size)
        meta = {k: v for k, v in first.items() if k != "items"}
        meta.update(pagesFetched=page, skipped=skipped)
        return list(found.values()), meta
