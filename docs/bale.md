# Bale Delivery (Optional)

In addition to Telegram, each new notification can be sent to your private
chat with a [Bale](https://bale.ai) bot, using Bale's official Bot API
(https://docs.bale.ai/) at `https://tapi.bale.ai/bot<token>/METHOD`. The
program calls `getMe`, `getUpdates`, and `sendMessage`.

Telegram and Bale are independent channels: each has its own delivery status
in the database (`delivery_status` for Telegram, `bale_status` for Bale), its
own send lock, and its own retries. One provider being down, rejecting a
message, or being misconfigured never blocks the other.

## Setup

1. In Bale, open `@botfather`, create a new bot, and copy its token.
2. Put these lines in `.env` (never commit this file):

   ```ini
   BALE_ENABLED='true'
   BALE_BOT_TOKEN='your-bale-bot-token'
   BALE_CHAT_ID=''
   ```

   `BALE_ENABLED` also accepts `1` and `yes`; any other value (or leaving it
   out) keeps Bale off.
3. Open your new bot in Bale and send `/start`. A bot cannot message you
   before you have started a chat with it.
4. Find your chat ID and copy the printed number into `BALE_CHAT_ID`:

   ```powershell
   .venv\Scripts\python.exe bale_cli.py chat-id
   ```
5. Verify the token and delivery:

   ```powershell
   .venv\Scripts\python.exe bale_cli.py test
   ```

   This calls `getMe`, then sends a fixed Persian test message. Check that it
   actually arrived in Bale.
6. Start (or restart) the monitor with `.\start.cmd`. Settings are read once
   at startup, so an already-running monitor must be restarted to pick up the
   new configuration.

Like the other helper commands, `bale_cli.py` loads the full `.env`, so the
Viana username and password must be present even though only the Bale values
are used.

## Commands

| Command | What it does |
|---|---|
| `python bale_cli.py chat-id` | Lists private chats that have messaged the bot, with ready-to-copy `BALE_CHAT_ID` values |
| `python bale_cli.py test` | Verifies the token with `getMe` and sends a fixed test message |
| `python bale_cli.py latest` | Re-sends the newest stored notification to Bale. The database is opened read-only, so delivery statuses and Telegram are not affected, and an old database is left unmigrated. If there is no database or no notification, nothing is sent and nothing is created |

## Behaviour

- **Separate queues.** A notification is `pending` for Bale until Bale
  confirms it, independently of its Telegram status. Failed sends stay
  `pending` and are retried on the next check cycle, oldest first.
- **Enabling later does not backfill.** Notifications saved while
  `BALE_ENABLED` was off are stored as `baseline` for Bale and are never sent
  to it. Only notifications that arrive while Bale is enabled are queued.
- **Enabled but incomplete configuration.** If Bale is enabled but the token
  or chat ID is missing, the monitor logs a warning and keeps running;
  Bale messages accumulate as `pending` and are sent once the configuration
  is completed and the monitor restarted.
- **Rejected messages.** If Bale refuses a message (HTTP 400), it stays
  `pending` and delivery continues with the next one, but after 3 rejections
  in a row the Bale queue pauses until the next cycle so a bad message or
  chat ID cannot hammer the API.
- **Possible duplicate.** If a request times out after Bale already received
  the message, the row stays `pending` and the message can be delivered
  twice. This is the same at-least-once behaviour as Telegram.
- **Formatting.** Bale messages use plain text with Markdown-style links
  (`[مشاهده در ویانا](url)`) instead of Telegram's HTML. Bale treats `*` and
  `_` specially, so titles containing them may render differently.
- **No proxy support.** The Bale connection ignores system proxy settings and
  connects directly; `TELEGRAM_PROXY` applies to Telegram only.
- **Secret handling.** The Bale token is redacted from logs, hidden from the
  settings object's representation, and never appears in error messages.
- **Auth alerts.** If Viana login is rejected, the warning is sent once to
  Bale as well as to Telegram (and retried on later cycles if sending the
  alert itself fails).

## Database migration

The first time an older database is opened by the updated program (monitor,
`run_sync.py`, `telegram_cli.py`, or `migrate_db.py`), it is upgraded
automatically:

- If the database contains notifications, a backup copy named
  `<database>.before-bale.db` (for example `data/viana.db.before-bale.db`) is
  made first, unless that backup already exists.
- A `bale_status` column is added. Rows still `pending` for Telegram are
  queued as `pending` for Bale; `baseline` and `sent` history stays
  `baseline` for Bale and is never sent.
- A leftover `eitaa_status` column from an earlier experiment, if present, is
  dropped.

To run the upgrade explicitly and see the per-provider counts:

```powershell
.venv\Scripts\python.exe migrate_db.py
```

It refuses to create a database that does not exist yet. See
[Database structure](database.md) for the full schema.
