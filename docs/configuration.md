# Configuration Guide

All configuration lives in a single `.env` file in the project folder, next to
`config.py`. Copy `.env.example` to `.env` and fill in your values:

```powershell
Copy-Item .env.example .env   # Windows
cp .env.example .env          # Linux / macOS
```

Keep the **single quotes** around every value, exactly as in `.env.example`.
This protects passwords or proxy URLs that contain characters such as `#` or
spaces. The file is read as UTF-8 (a Windows BOM is also accepted), and values
are taken literally — no variable interpolation is performed.

> ⚠️ `.env` contains your real Viana password and bot tokens. It is
> listed in `.gitignore` and must never be committed or shared.

## Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `VIANA_USERNAME` | ✅ | — | Your Viana LMS username |
| `VIANA_PASSWORD` | ✅ | — | Your Viana LMS password |
| `VIANA_DB_PATH` | ❌ | `data/viana.db` | SQLite database location. A relative path is relative to the project folder, not to where you run the command from |
| `TELEGRAM_BOT_TOKEN` | ✅ for `main.py` and `telegram_cli.py` | — | Bot token issued by @BotFather |
| `TELEGRAM_CHAT_ID` | ✅ for `main.py`, `telegram_cli.py test/send` | — | Numeric ID of your private chat with the bot |
| `TELEGRAM_PROXY` | ❌ | — | Proxy used **only** for Telegram, e.g. `socks5h://127.0.0.1:10808`. Leave empty if a VPN alone reaches Telegram |
| `POLL_INTERVAL_SECONDS` | ❌ | `300` | Seconds between checks. Whole numbers only; values below `60` are raised to `60` |
| `BALE_ENABLED` | ❌ | off | `true`, `1`, or `yes` turns on the optional Bale channel; anything else leaves it off |
| `BALE_BOT_TOKEN` | ✅ if Bale is enabled, and for `bale_cli.py` | — | Token from Bale's `@botfather` |
| `BALE_CHAT_ID` | ✅ if Bale is enabled, and for `bale_cli.py test/latest` | — | Numeric ID of your private chat with the Bale bot |

See the [Bale guide](bale.md).

Notes:

- `check_login.py`, `check_notifications.py`, and `run_sync.py` only need the
  Viana credentials; the Telegram values are required when actually sending.
  Every helper command loads the full `.env`, so the Viana credentials must be
  present even for `bale_cli.py` and `migrate_db.py`.
- If Bale is enabled but its token or chat ID is missing, the monitor logs a
  warning and keeps running; Bale messages accumulate as `pending` until the
  configuration is completed and the monitor restarted. Notifications saved
  while Bale is disabled are never queued for it.
- The Viana and Bale connections deliberately ignore system proxy settings
  and connect directly; only Telegram traffic uses `TELEGRAM_PROXY`.
- A proxy URL may itself contain a password. It is treated as a secret: it is
  hidden from the settings object's representation and redacted from logs.

## Telegram bot setup

1. Open Telegram and talk to [@BotFather](https://t.me/BotFather).
2. Send `/newbot`, choose a display name and a username ending in `bot`.
3. BotFather replies with an HTTP API token like `123456789:AA...`. Put it in
   `.env` as `TELEGRAM_BOT_TOKEN`.
4. Open your new bot and send it `/start`. A bot cannot message you before you
   have started a chat with it.
5. Find your chat ID:

   ```powershell
   .venv\Scripts\python.exe telegram_cli.py chat-id
   ```

   It prints a ready-to-paste `TELEGRAM_CHAT_ID='...'` line for each private
   chat that has messaged the bot. Copy yours into `.env`.
6. Verify delivery:

   ```powershell
   .venv\Scripts\python.exe telegram_cli.py test
   ```

   You should receive the Persian test message "✅ آزمایش ربات ویانا موفق بود."

If Telegram is unreachable from your network, either keep a VPN connected
while the monitor runs, or point `TELEGRAM_PROXY` at a local SOCKS5/HTTP proxy
(the `requests[socks]` dependency provides SOCKS support). The
`socks5h://` scheme makes DNS resolution happen through the proxy as well,
which is usually what you want.

## Bale bot setup

Bale delivery is optional and off by default. The full setup — creating the
bot with `@botfather` inside Bale, finding your chat ID with
`bale_cli.py chat-id`, and verifying with `bale_cli.py test` — is in the
[Bale guide](bale.md).

## Changing settings later

Settings are read once at startup. After editing `.env`, restart the monitor
(`.\stop.cmd`, then `.\start.cmd`) for the changes to take effect. Changing
`VIANA_DB_PATH` points the monitor at a different database — a fresh database
means a fresh baseline, so existing notifications will not be re-sent.
