# Database Structure

Notifications are stored in a local SQLite database, by default at
`data/viana.db` (configurable with `VIANA_DB_PATH`). The schema is created
automatically on first use; older databases are upgraded automatically, after a backup. The database file
contains your notification history, so it is excluded from Git via
`.gitignore` (`data/` and `*.db`) and should be treated as private.

## Tables

### `notifications`

One row per Viana notification, keyed by Viana's own `notificationId`.

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Viana's `notificationId` |
| `operation_type` | INTEGER | Viana's `operationTypeId` (may be NULL) |
| `category` | TEXT | `citra_session`, `exercise`, `exam`, `content`, or `unknown` |
| `event` | TEXT | `added`, `edited`, `deleted`, `opened`, `locked`, or `unknown` |
| `label` | TEXT | Persian label shown in the Telegram message |
| `text` | TEXT | Cleaned plain-text version of the notification |
| `raw_template` | TEXT | Original HTML template exactly as received from Viana |
| `links` | TEXT | JSON list of absolute Viana URLs found in the template |
| `created_at` | TEXT | Creation timestamp exactly as sent by the API |
| `jalali_date` | TEXT | Creation date/time converted to Jalali with Persian digits |
| `course` | TEXT | Extracted course name, or NULL if not present in the wording |
| `title` | TEXT | Extracted item title, or NULL if not present |
| `session_number` | INTEGER | Citra session number when the title is exactly "session N" |
| `mentioned_date` | TEXT | A Jalali date mentioned inside the title (no year), kept separate from `created_at` |
| `course_id` | INTEGER | Course ID taken from the notification link |
| `item_id` | INTEGER | Item ID taken from the notification link, when present |
| `delivery_status` | TEXT | Telegram state: `baseline`, `pending`, or `sent` (enforced by a CHECK constraint) |
| `bale_status` | TEXT | Bale state: `baseline`, `pending`, or `sent` (added by automatic migration; see below) |
| `first_seen_at` | TEXT | When this program first stored the row (UTC, `CURRENT_TIMESTAMP`) |

### `meta`

Small key/value table for program state:

| Key | Values | Meaning |
|---|---|---|
| `baseline_done` | `1` | The first sync has completed; new rows are `pending`, not `baseline` |
| `newest_first` | `1` / `0` | Whether the baseline showed notifications ordered newest-first, which allows early-stopping page fetches on later cycles |

## Delivery lifecycle

```text
first sync ──► baseline   (stored silently, never sent)
later syncs ─► pending    (new notification, waiting for the provider)
                  │
                  ▼  the provider confirms the message
                sent
```

This lifecycle runs independently for each provider: a row can be `sent` for
Telegram while still `pending` for Bale, and each channel retries only its
own queue. Rows saved while Bale is disabled get `bale_status = 'baseline'`
and are never sent to Bale.

Rules that keep delivery reliable:

- Inserts use `ON CONFLICT(id) DO NOTHING`, so re-fetching the same
  notification never creates a duplicate or resets its status.
- A row moves from `pending` to `sent` only after Telegram confirms that
  specific message, one row at a time. A crash between messages loses
  nothing and re-sends nothing.
- All writes of one sync happen in a single transaction: either the whole
  batch (and the baseline flag) is stored, or none of it is.
- Pending rows are read inside that provider's send lock, so two processes
  cannot deliver the same message twice.

## Inspecting the database

Any SQLite browser works. A few useful queries:

```sql
-- How many notifications in each state, per provider?
SELECT delivery_status, COUNT(*) FROM notifications GROUP BY delivery_status;
SELECT bale_status, COUNT(*) FROM notifications GROUP BY bale_status;

-- What is still waiting to be sent to Telegram / to Bale?
SELECT id, label, course, title, jalali_date
FROM notifications WHERE delivery_status = 'pending'
ORDER BY created_at, id;
SELECT id, label, course, title, jalali_date
FROM notifications WHERE bale_status = 'pending'
ORDER BY created_at, id;

-- Most recent notifications
SELECT id, category, event, course, title, jalali_date, delivery_status
FROM notifications ORDER BY created_at DESC, id DESC LIMIT 20;
```

## Resetting

Deleting `data/viana.db` resets everything: the next run performs a fresh
baseline and does not send the existing notifications. To re-test delivery of
a single notification without a full reset, use the testing aid:

```powershell
.venv\Scripts\python.exe run_sync.py --forget-latest
```

This removes the newest notification from the local database before syncing,
so the sync finds it again as `pending` and the monitor (or
`telegram_cli.py send`) will deliver it.

## Migration to per-provider status

Older databases are upgraded automatically the first time the updated program
opens them (monitor, `run_sync.py`, `telegram_cli.py`, or `migrate_db.py`):

- If the database contains notifications, a backup named
  `<database>.before-bale.db` (for example `data/viana.db.before-bale.db`) is
  made first, unless that backup already exists. The backup contains your
  notification history — keep it private, and note it is covered by the
  `*.db` rule in `.gitignore`.
- The `bale_status` column is added. Rows still `pending` for Telegram are
  queued as `pending` for Bale; `baseline` and `sent` history becomes
  `baseline` for Bale and is never sent.
- A leftover `eitaa_status` column from an earlier experiment, if present, is
  dropped.

Run `python migrate_db.py` to perform the upgrade explicitly and print the
per-provider counts; it refuses to create a database that does not exist.
`bale_cli.py latest` is the exception: it opens the database read-only and
leaves an old database unmigrated.
