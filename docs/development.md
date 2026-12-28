# Development Notes

## Running the tests

The tests need no network, no Viana account, and no Telegram bot: the Viana
and Telegram servers are faked, and databases are created in temporary
folders.

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v   # Windows
.venv/bin/python -m unittest discover -s tests -v           # Linux / macOS
```

| Test file | Covers |
|---|---|
| `tests/test_extract.py` | Structured-field extraction from notification templates based on real Viana wording (IDs anonymized) |
| `tests/test_processor.py` | HTML cleaning, link rebuilding, operation-type mapping, Jalali dates |
| `tests/test_session.py` | Session expiry detection, single re-login, rejected-login behaviour |
| `tests/test_database.py` | Baseline, de-duplication, paging, incomplete-fetch protection, restart persistence |
| `tests/test_telegram.py` | Delivery state transitions, failures mid-batch, rejected messages, send lock, message formatting/escaping |
| `tests/test_monitor.py` | The monitor loop when Telegram or Viana is down, and the rejected-login alert |
| `tests/test_bale.py` | Bale delivery, independent per-provider retries, migration (with/without the old `eitaa_status` column), `bale_cli.py latest`, and Bale settings |

## Manual checks against the real services

These use your real `.env` credentials and talk to the real Viana/Telegram
servers. They print no passwords, tokens, or cookie values.

```powershell
.venv\Scripts\python.exe check_login.py          # login + session proof
.venv\Scripts\python.exe check_notifications.py  # fetch/parse report + recovery check
.venv\Scripts\python.exe run_sync.py             # one sync, sends nothing
.venv\Scripts\python.exe telegram_cli.py test    # Telegram test message
.venv\Scripts\python.exe telegram_cli.py preview # pending messages to a file
.venv\Scripts\python.exe bale_cli.py test        # Bale token check + test message
.venv\Scripts\python.exe bale_cli.py latest      # re-send newest notification to Bale (read-only)
.venv\Scripts\python.exe migrate_db.py           # upgrade database, print per-provider counts
```

`check_notifications.py` writes `data\sample_report.txt` and
`data\unparsed.txt` containing raw notification templates. The `data/` folder
is git-ignored; keep those reports private and delete them when you are done.

## Adding a new notification type

When Viana sends an `operationTypeId` that is not in
`app/processor.py`'s `OPERATIONS` table, the notification is still stored and
delivered with a generic Persian label (`ℹ️ اعلان (نوع N)`) and its full text.
Nothing is dropped, so an unknown type is never urgent.

To label a new type properly:

1. Confirm the type's meaning from real notifications — for example with the
   type counts and samples printed by `check_notifications.py`. Do not guess
   from the numeric ID alone.
2. Add the mapping to `OPERATIONS` in `app/processor.py`, reusing an existing
   category/event pair if the wording matches one of the sentence patterns in
   `app/extract.py` (`PREFIXES` / `SENTENCES`). If the wording is new, extend
   those patterns carefully: extraction must only fill fields that are really
   present in the text.
3. Add a sample to `tests/test_extract.py` with anonymized course/item IDs,
   and extend the verified-types expectation in `tests/test_processor.py`.
4. Run the full test suite.

Note that rows already stored keep the label they were saved with; only newly
arriving notifications get the improved label.

## Design choices worth keeping

- **Download first, write second.** A sync writes to SQLite only after the
  complete fetch succeeds, so partial data can never look like new
  notifications later.
- **Never retry a rejected login.** Temporary failures retry; credential
  failures stop and ask for a human. This protects the account from lockout.
- **Pending until confirmed.** Delivery state changes only on the provider's
  confirmation, per message and per channel, which makes crashes and VPN
  outages harmless and keeps Telegram and Bale independent.
- **Be gentle with the university server.** Minimum 60-second poll interval,
  1-second pauses between page requests, and early-stopping fetches once the
  ordering is known.
- **Secrets stay out of logs and errors.** Log formatting redacts the
  password, token, and proxy; Telegram errors are rebuilt without the request
  URL (which contains the token).
