import logging

import requests

from app.errors import ProviderError, Rejected

logging.getLogger("urllib3").setLevel(logging.ERROR)

API = "https://tapi.bale.ai"


class BaleError(ProviderError):
    pass


class BaleRejected(BaleError, Rejected):
    pass


class BaleClient:
    def __init__(self, token: str, session=None):
        if not token:
            raise BaleError("BALE_BOT_TOKEN is missing in .env")
        self._token = token
        if session is None:
            session = requests.Session()
            session.trust_env = False
        self.session = session

    def call(self, method: str, payload: dict | None = None):
        try:
            response = self.session.post(
                f"{API}/bot{self._token}/{method}", json=payload or {}, timeout=(10, 30))
            data = response.json()
        except (requests.RequestException, ValueError) as error:
            raise BaleError(f"Cannot reach Bale ({type(error).__name__})") from None
        if not isinstance(data, dict):
            raise BaleError("Bale returned an unexpected reply")
        if data.get("ok") is True:
            return data.get("result")
        code = data.get("error_code") or response.status_code
        reason = str(data.get("description", "")).replace(self._token, "***")[:200]
        if code == 400:
            raise BaleRejected(f"Bale refused the request: {reason}")
        raise BaleError(f"Bale error {code}: {reason}")

    def send(self, chat_id: str, text: str) -> None:
        self.call("sendMessage", {"chat_id": chat_id, "text": text})
