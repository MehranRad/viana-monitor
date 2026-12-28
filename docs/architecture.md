# Architecture and Execution Flow

Viana Monitor is a small, single-process Python application. It has no web
server and no external database: one process polls the Viana LMS, stores what
it finds in a local SQLite file, and delivers new notifications through the
Telegram Bot API, and optionally to a Bale bot as a second,
independent delivery channel.

## Components

| Module | Responsibility |
|---|---|
| `config.py` | Reads `.env` into an immutable `Settings` object; validates the poll interval (minimum 60 seconds) |
| `app/auth.py` | Logs in to Viana (`POST /api/Account/Login`), keeps the authenticated `requests` session and its `Token` cookie |
| `app/api.py` | Fetches notifications (`GET /api/Notification/FetchNotification`) page by page; retries temporary failures and re-logs in once when the session has expired |
| `app/extract.py` | Extracts structured fields (title, course, session number, mentioned date, course/item IDs) from Viana's Persian sentence templates |
| `app/processor.py` | Turns a raw API item into a `Notification`: clean Persian text, absolute links, category/event label, Jalali date |
| `app/database.py` | SQLite storage; baseline detection, de-duplication by notification ID, delivery state |
| `app/sync.py` | One monitoring cycle: download everything first, then save what is new |
| `app/delivery.py` | Formats pending notifications (Telegram HTML or Bale plain text) and sends them oldest-first, per provider |
| `app/errors.py` | Shared provider errors (`ProviderError`, `Rejected`) used by both delivery clients |
| `app/telegram_bot.py` | Minimal Telegram Bot API client; the token never appears in errors or logs |
| `app/bale_bot.py` | Minimal Bale Bot API client; the token never appears in errors or logs |
| `app/monitor.py` | The continuous loop: check Viana → send pending → wait → repeat |
| `main.py` | Entry point: logging with secret redaction, single-instance lock, stop-file handling |

## One monitoring cycle

1. **Log in if needed.** The first cycle logs in; later cycles reuse the session.
2. **Fetch.** Pages of 10 notifications are downloaded until the reported total
   is reached or a page adds nothing new (with a hard safety limit of 200
   pages). Once a baseline exists and the list is known to be newest-first,
   paging stops early when a whole page is already stored, so a routine check
   usually costs a single request. A 1-second pause between page requests
   keeps the load on the university server low.
3. **Save.** Everything is downloaded *before* anything is written, so a
   network failure mid-fetch saves nothing. New IDs are inserted in one
   transaction; IDs that already exist are ignored.
4. **Deliver.** Pending notifications are formatted and sent to each
   configured channel (Telegram, then Bale if enabled) oldest-first, with a
   1-second pause between messages. Each message is marked `sent` for that
   provider immediately after the provider confirms it; the two channels
   keep separate statuses, locks, and retries, so one failing never blocks
   the other.
5. **Wait.** The loop sleeps for `POLL_INTERVAL_SECONDS`, checking the stop
   file once per second so `stop.cmd` takes effect promptly.

## Baseline, pending, sent

Every stored notification has one of three delivery states **per provider**
(`delivery_status` for Telegram, `bale_status` for Bale; see
[Database structure](database.md)):

- **`baseline`** — existed before the first successful sync; never sent.
- **`pending`** — new, waiting for that provider's confirmation.
- **`sent`** — delivered and confirmed.

The baseline is recorded with an explicit flag, not by checking whether the
table is empty, so an account that starts with zero notifications still gets a
correct baseline. If the very first fetch does not return every notification,
nothing is saved and the run must be repeated — otherwise a missed old
notification would later be mistaken for a new one.

## Session expiry and re-login rules

Viana does not always signal an expired session with an HTTP error. The API
client treats all of these as "logged out":

- HTTP 301/302 redirect, 401, or 403
- HTTP 200 with a non-JSON body (typically an HTML login page)
- HTTP 200 JSON whose message says the user has been logged out of the system
  (Persian message, matched tolerantly across Arabic/Persian letter forms)

On expiry, the client logs in **once** and retries the request. If it is still
logged out, the cycle fails with a `SessionError` and is retried on the next
poll. A login that Viana *rejects* (wrong password, OTP, CAPTCHA) is
remembered and never retried automatically — repeated attempts could lock the
account. In that state the monitor stops checking Viana, sends one warning to
each configured channel, and waits for a human to fix the problem and
restart it. (An HTTP 429 from the login endpoint is treated as temporary:
it is logged and retried on the next cycle, not as a rejected login.)

Temporary network errors and HTTP 5xx responses are retried up to 3 attempts
with increasing delays, both for the notification API and (by keeping messages
`pending`) for Telegram and Bale delivery.

## Failure behaviour

| Failure | Behaviour |
|---|---|
| Viana unreachable / 5xx / 429 | Logged as a warning; retried next cycle. Pending messages are still sent to both channels |
| Session expired | One automatic re-login, then the request is retried |
| Login rejected (password/OTP/CAPTCHA) | Viana checks stop until restart; one warning is sent to each configured channel |
| Telegram unreachable (VPN off, proxy down) | Messages stay `pending` and are sent on a later cycle |
| Telegram rejects one message (HTTP 400) | That message stays `pending` and is logged; the remaining messages are still sent |
| Telegram rate limit (HTTP 429) | Delivery pauses; messages stay `pending` |
| Bale unreachable or error (non-400) | Bale messages stay `pending` for the next cycle; Telegram delivery is unaffected |
| Bale rejects messages (HTTP 400) | Each stays `pending`; after 3 rejections in a row the Bale queue pauses until the next cycle |
| Bale enabled but token/chat ID missing | Warning logged; monitor keeps running and Bale messages accumulate as `pending` |
| Process crashes or is stopped | Nothing is lost: unsent rows are still `pending`, and the send lock is released automatically |
| Second copy started | Exits with "The monitor is already running" (single-instance lock) |

## Concurrency

Two SQLite-based locks keep copies of the program from interfering:

- A **single-instance lock** in `main.py` ensures only one monitor runs.
- A **send lock** per provider in `app/delivery.py` ensures only one process
  (monitor or `telegram_cli.py send`) delivers to that provider at a time,
  so a notification cannot be sent twice by overlapping runs.

Both locks are held through open SQLite transactions and are released
automatically if a process crashes — there are no stale lock files to clean up.

## Notification processing

Viana returns each notification as an HTML sentence template plus an
`operationTypeId`. Processing (`app/processor.py` + `app/extract.py`):

1. Strips `script`/`style` tags and converts block elements to line breaks,
   producing clean Persian text.
2. Rebuilds relative router links (e.g. `/course/101`) as absolute URLs under
   the LMS path, keeping only `http`/`https` links, de-duplicated.
3. Maps the 12 verified operation types to a category and event
   (Citra session / exercise / exam / content × added / edited / deleted /
   opened / locked). Unknown types keep their full text with a generic label.
4. Extracts title and course from the sentence template when the wording
   matches a known pattern, using the embedded link to mark one field exactly.
   Values that are not really present stay empty — nothing is guessed.
5. Converts the creation timestamp to a Jalali date/time with Persian digits.
   A date mentioned inside a title (e.g. "5 Dey") is stored separately and is
   never confused with the creation date.

The Telegram message shows the course, item title, event label, Jalali date,
and up to three "view in Viana" links. If title/course could not be extracted,
the original sentence is included instead. All values are length-clipped
(using Telegram's UTF-16 counting) and HTML-escaped before sending. The Bale
message carries the same fields as plain text with Markdown-style links and
the same clipping, without HTML escaping.
