"""Phase 3 test: fetch everything, parse it, and check session recovery."""
import logging
from collections import Counter

import requests
from bs4 import BeautifulSoup

from app.api import ApiError, ViannaApi
from app.auth import AuthError, ViannaAuth
from app.processor import process
from config import BASE_DIR, BASE_URL, load_settings


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    settings = load_settings()
    auth = ViannaAuth(BASE_URL, settings.username, settings.password)
    auth.login()
    api = ViannaApi(auth)

    items, meta = api.fetch_all()
    notes = [process(item, BASE_URL) for item in items]
    print(f"Fetched {len(notes)} of {meta.get('totalCount')} notifications")
    print(f"Pages fetched: {meta['pagesFetched']} (API pageCount: {meta.get('pageCount')})")
    print(f"Items skipped (no ID): {meta['skipped']}")
    print(f"Types: {dict(Counter(n.operation_type for n in notes))}")
    print(f"Empty text: {sum(not n.text for n in notes)}")
    print(f"With links: {sum(bool(n.links) for n in notes)}")
    tags = Counter()
    for n in notes:
        for tag in BeautifulSoup(n.raw_template, "html.parser").find_all(True):
            tags[f"{tag.name}{sorted(tag.attrs)}"] += 1
    print(f"HTML tags: {dict(tags)}")

    unparsed = [n for n in notes if not (n.title and n.course)]
    print(f"Title and course extracted: {len(notes) - len(unparsed)}/{len(notes)}")
    print(f"Session numbers: {sum(n.session_number is not None for n in notes)}")
    print(f"Dates inside titles: {sum(n.mentioned_date is not None for n in notes)}")
    print(f"Not parsed, by type: {dict(Counter(n.operation_type for n in unparsed))}")
    unparsed_path = BASE_DIR / "data" / "unparsed.txt"
    unparsed_path.parent.mkdir(exist_ok=True)
    unparsed_path.write_text("\n\n".join(f"{n.operation_type}: {n.raw_template}" for n in unparsed),
                             encoding="utf-8-sig")

    after = api.fetch_page(1)
    print(f"Unread before/after: {meta.get('unReadCount')} / {after.get('unReadCount')}")

    report, shown = [], Counter()
    for n in notes:
        if shown[n.operation_type] < 2:
            shown[n.operation_type] += 1
            report.append(f"=== type {n.operation_type} ({n.event}) | {n.jalali_date}\n"
                          f"--- raw\n{n.raw_template}\n--- text\n{n.text}\n"
                          f"--- links\n" + "\n".join(n.links))
    path = BASE_DIR / "data" / "sample_report.txt"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n\n".join(report), encoding="utf-8-sig")
    print(f"Examples saved to: {path}")
    print("FETCH TEST: PASS")
    return auth, api


def check_recovery(auth, api) -> None:
    """Break our own token, then confirm one re-login repairs the session."""
    auth._set_token_cookie("invalid-token")
    response = api._get({"pageSize": 1, "pageNumber": 1})
    try:
        code = response.json()["messageResponse"].get("statusCode")
    except (ValueError, KeyError, TypeError, AttributeError):
        code = None
    print(f"Logged-out reply: HTTP {response.status_code}, statusCode {code}")
    before = api.relogins
    api.fetch_page(1)
    print(f"RECOVERY TEST: PASS (re-logins: {api.relogins - before})")


if __name__ == "__main__":
    errors = (AuthError, ApiError, requests.RequestException)
    try:
        session = main()
    except errors as error:
        raise SystemExit(f"FETCH TEST: FAIL: {type(error).__name__}: {error}")
    try:
        check_recovery(*session)
    except errors as error:
        raise SystemExit(f"RECOVERY TEST: FAIL: {type(error).__name__}: {error}")
