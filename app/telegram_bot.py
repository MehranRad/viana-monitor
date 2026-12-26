"""Minimal Telegram Bot API client. The token never appears in errors or logs."""
import logging

import requests

# urllib3 log messages can contain the request URL, and the URL contains the token
logging.getLogger("urllib3").setLevel(logging.ERROR)


class TelegramError(Exception):
    """Sending failed and trying other messages now would not help."""


class MessageRejected(TelegramError):
    """Telegram refused this particular message; others may still work."""


class TelegramClient:
    def __init__(self, token: str, proxy: str = "", session=None):
        if not token:
            raise TelegramError("TELEGRAM_BOT_TOKEN is missing in .env")
        self._token = token
        self.session = session or requests.Session()
        self.proxies = {"https": proxy} if proxy else None

    def call(self, method: str, payload: dict | None = None):
        try:
            response = self.session.post(
                f"https://api.telegram.org/bot{self._token}/{method}",
                json=payload or {}, timeout=(10, 30), proxies=self.proxies)
            data = response.json()
        except (requests.RequestException, ValueError) as error:
            # "from None": the original message includes the URL with the token
            raise TelegramError(
                f"Cannot reach Telegram ({type(error).__name__}). Is the VPN on?") from None
        if data.get("ok"):
            return data.get("result")
        code = data.get("error_code")
        reason = str(data.get("description", "")).replace(self._token, "***")
        if code == 429:
            wait = (data.get("parameters") or {}).get("retry_after")
            raise TelegramError(f"Telegram rate limit, retry after {wait} seconds")
        if code == 400 and "chat not found" not in reason.lower():
            raise MessageRejected(f"Telegram refused the message: {reason}")
        raise TelegramError(f"Telegram error {code}: {reason}")

    def send(self, chat_id: str, text: str) -> None:
        self.call("sendMessage", {
            "chat_id": chat_id, "text": text, "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True}})
