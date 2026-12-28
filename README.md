# 🔔 Viana Monitor (خبرچین ویانا)

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Database-003B57?logo=sqlite&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-Bot%20API-26A5E4?logo=telegram&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)

## 📋 Overview

A personal Python automation tool that watches my university notifications on the **Viana LMS** (Vali-e-Asr University of Rafsanjan) and sends every new notification to me through a **Telegram bot** — and, optionally, a **Bale bot** as a second, independent delivery channel — so I don't have to keep checking the LMS website for new Citra sessions, exercises, exams, or course content.

> **Note:** This is an unofficial personal project. It is not affiliated with Vali-e-Asr University or the Viana LMS, and it only ever logs in with my own account. It does not bypass OTP or CAPTCHA checks — if Viana asks for one, the program stops and tells me to log in with a browser.

---

## ✨ Features

- **Automatic Viana login** with session-cookie handling, including setting the token cookie manually when the server does not set it.
- **Session recovery** — an expired session is detected (redirect, HTTP 401/403, a non-JSON reply, or Viana's Persian "logged out" message) and repaired with exactly one re-login. A *rejected* login is never retried automatically, so the account cannot be locked by repeated attempts.
- **Complete, careful fetching** — notifications are downloaded page by page (with a safety limit), de-duplicated by ID, and nothing is saved if the download fails halfway.
- **Baseline on first run** — everything that already exists is stored silently and *not* sent to Telegram or Bale. Only notifications that appear afterwards are delivered.
- **Persian notification processing** — HTML templates are cleaned into readable Persian text, links are rebuilt as full Viana URLs, Gregorian dates are converted to Jalali (Shamsi) dates with Persian digits, and structured fields (course, title, session number, a date mentioned in the title, course/item IDs) are extracted from Viana's sentence templates.
- **Known event types** — 12 verified Viana operation types are labelled in Persian (Citra session / exercise / exam / content × added, edited, deleted, opened, locked). Unknown types are still stored and delivered with a generic label instead of being dropped or guessed.
- **Reliable, independent delivery** — new notifications stay `pending` in SQLite until each provider confirms them, are sent oldest-first, and are marked `sent` one by one, separately for Telegram and for the optional Bale channel. If one provider (or the VPN) is down, its messages simply wait for the next cycle without blocking the other channel; a rejected message does not block the rest of its queue.
- **Continuous monitoring** at a configurable interval (default 5 minutes, minimum 60 seconds to be gentle with the university server).
- **Windows friendly** — `start.cmd` / `stop.cmd` helpers, rotating logs, and automatic startup through Windows Task Scheduler.
- **Secret-safe logging** — the password, bot token, and proxy are redacted from log output, and the token never appears in error messages.

---

## 🔄 How It Works

```mermaid
flowchart TD
    A[Log in to Viana LMS] --> B[Fetch notifications page by page]
    B --> C{First run?}
    C -- Yes --> D[Store everything as baseline<br/>nothing is sent]
    C -- No --> E[Store only unseen IDs<br/>as pending]
    D --> F[Wait for the poll interval]
    E --> G[Send pending notifications<br/>to Telegram and Bale, oldest first]
    G --> H[Mark each confirmed<br/>message as sent]
    H --> F
    F --> B
```

Each cycle, the monitor checks Viana first and then sends whatever is pending — so even if Viana is temporarily unavailable, already-saved notifications still go out. If login is rejected, Viana checks stop until the program is restarted and a warning is sent once to each configured channel, instead of retrying a bad password forever.

More detail: [Architecture and execution flow](docs/architecture.md).

---

## 🛠 Technologies Used

| Technology | Purpose |
|---|---|
| Python 3.10+ | Application language |
| [Requests](https://requests.readthedocs.io/) | HTTP client for the Viana API and the Telegram/Bale Bot APIs (with SOCKS proxy support for Telegram) |
| [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) | Parsing notification HTML templates |
| [python-dotenv](https://github.com/theskumar/python-dotenv) | Reading configuration from `.env` |
| [jdatetime](https://github.com/slashmili/python-jalali) | Gregorian → Jalali date conversion |
| SQLite | Local storage of notifications and delivery state |
| Telegram Bot API | Delivering new notifications |
| [Bale Bot API](https://docs.bale.ai/) | Optional second delivery channel |

---

## 🟢 Bale delivery (optional)

Each new notification can also be sent to your private chat with a [Bale](https://bale.ai) bot, using Bale's [official Bot API](https://docs.bale.ai/). Telegram and Bale keep separate delivery statuses and retries, so one failing never blocks the other. See the [Bale guide](docs/bale.md).

---

## 📂 Repository Structure

```text
viana-monitor/
├── app/
│   ├── auth.py          # Viana login and the authenticated session
│   ├── api.py           # Notification API: paging, retries, re-login
│   ├── extract.py       # Structured fields from Persian sentence templates
│   ├── processor.py     # Raw notification → clean text, links, Jalali date
│   ├── database.py      # SQLite storage and delivery state
│   ├── sync.py          # One cycle: fetch from Viana, save what is new
│   ├── delivery.py      # Format pending notifications and send them
│   ├── telegram_bot.py  # Minimal Telegram Bot API client
│   ├── bale_bot.py      # Minimal Bale Bot API client
│   ├── errors.py        # Shared delivery errors
│   └── monitor.py       # The continuous check → send → wait loop
├── tests/               # Unit tests (no network, no real credentials)
├── docs/                # Architecture, configuration, database and development docs
├── config.py            # Settings, read from .env
├── main.py              # Run the monitor continuously
├── check_login.py       # Verify login + session (prints no secrets)
├── check_notifications.py # Fetch/parse report + session-recovery check
├── run_sync.py          # Run a single sync; sends nothing
├── telegram_cli.py      # Telegram setup: chat-id, test, preview, send
├── bale_cli.py          # Bale setup: chat-id, test, latest
├── migrate_db.py        # Upgrade the database and show delivery counts
├── start.cmd            # Windows: start the monitor in the background
├── stop.cmd             # Windows: ask the monitor to stop
├── requirements.txt
├── .env.example         # Configuration template (placeholders only)
└── .gitignore
```

---

## 📋 Prerequisites

- **Python 3.10 or newer**
- A **Viana LMS account** (your own username and password)
- A **Telegram bot** created with [@BotFather](https://t.me/BotFather), and its bot token
- Optionally, a **Bale bot** created with `@botfather` inside Bale, if you want the second delivery channel
- Network access to Viana and Telegram (and to Bale, if enabled). If Telegram is only reachable through a VPN/proxy in your country, the VPN must be on (or a proxy configured — see below)

---

## 🚀 Installation

### Windows (PowerShell)

```powershell
git clone https://github.com/MehranRad/viana-monitor.git
cd viana-monitor
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

### Linux / macOS

```bash
git clone https://github.com/MehranRad/viana-monitor.git
cd viana-monitor
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Then edit `.env` and fill in your values (next section). **Never commit `.env`** — it is already listed in `.gitignore`.

---

## ⚙️ Configuration

All settings live in `.env` in the project folder. Keep the single quotes around each value, exactly as in `.env.example`:

```ini
VIANA_USERNAME='your-viana-username'
VIANA_PASSWORD='your-viana-password'
VIANA_DB_PATH=''
TELEGRAM_BOT_TOKEN='123456789:your-bot-token'
TELEGRAM_CHAT_ID='123456789'
TELEGRAM_PROXY=''
POLL_INTERVAL_SECONDS='300'
BALE_ENABLED='false'
BALE_BOT_TOKEN=''
BALE_CHAT_ID=''
```

| Variable | Required | Description |
|---|---|---|
| `VIANA_USERNAME` | ✅ | Your Viana LMS username |
| `VIANA_PASSWORD` | ✅ | Your Viana LMS password |
| `VIANA_DB_PATH` | ❌ | SQLite database location. Default: `data/viana.db` (relative paths are relative to the project folder) |
| `TELEGRAM_BOT_TOKEN` | ✅ for `main.py` | Bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | ✅ for `main.py` | Your personal chat ID with the bot (how to find it below) |
| `TELEGRAM_PROXY` | ❌ | Proxy for Telegram only, e.g. `socks5h://127.0.0.1:10808`, if a VPN alone is not enough |
| `POLL_INTERVAL_SECONDS` | ❌ | Seconds between checks. Default `300`, minimum `60` |
| `BALE_ENABLED` | ❌ | `true` (or `1`/`yes`) enables the optional Bale channel; anything else leaves it off |
| `BALE_BOT_TOKEN` | ✅ if Bale is enabled | Bot token from Bale's `@botfather` |
| `BALE_CHAT_ID` | ✅ if Bale is enabled | Your private chat ID with the Bale bot (see the [Bale guide](docs/bale.md)) |

Full reference, including both bot setups: [Configuration guide](docs/configuration.md) and [Bale guide](docs/bale.md).

### Finding your Telegram chat ID

1. Create a bot with [@BotFather](https://t.me/BotFather) (`/newbot`) and put its token in `.env`.
2. Open your new bot in Telegram and send it `/start`.
3. Run:

   ```powershell
   .venv\Scripts\python.exe telegram_cli.py chat-id
   ```

4. Copy the printed `TELEGRAM_CHAT_ID='...'` line into `.env`.

---

## ▶️ Usage

### Recommended first run

Run these once, in order, to verify each part before starting the monitor:

```powershell
.venv\Scripts\python.exe check_login.py        # 1. Login and session work?
.venv\Scripts\python.exe run_sync.py           # 2. First sync = baseline (nothing is sent)
.venv\Scripts\python.exe telegram_cli.py test  # 3. Telegram test message
```

After step 2, the database contains all current notifications as `baseline`. From then on, only genuinely new notifications become `pending` and are sent.

### Running the monitor

**Windows:**

```powershell
.\start.cmd
```

This starts the monitor in the background (no console window) and shows a live view of `logs\viana.log`. Pressing `Ctrl+C` closes only the log view — the monitor keeps running.

**Any platform (foreground):**

```bash
python main.py
```

### Stopping the monitor

**Windows:**

```powershell
.\stop.cmd
```

This creates `data\stop.flag`; the monitor exits cleanly after its current check. In the foreground, `Ctrl+C` also works. Only one copy of the monitor can run at a time — a second copy logs a warning and exits.

### Helper commands

| Command | What it does |
|---|---|
| `python check_login.py` | Logs in and proves the session works. Prints no password, token, or cookie values |
| `python check_notifications.py` | Fetches and parses everything, writes sample reports to `data\`, and verifies session recovery. **The reports contain your real notifications — keep them private** |
| `python run_sync.py` | One sync cycle; sends nothing. `--forget-latest` (testing only) removes the newest notification from the local database first |
| `python telegram_cli.py chat-id` | Shows your chat ID after you send `/start` to the bot |
| `python telegram_cli.py test` | Sends a fixed test message (no database involved) |
| `python telegram_cli.py preview` | Writes pending messages to `data\preview.txt`; sends nothing |
| `python telegram_cli.py send` | Sends pending notifications after you type `SEND` to confirm |
| `python bale_cli.py chat-id` | Shows your Bale chat ID after you send `/start` to the Bale bot |
| `python bale_cli.py test` | Verifies the Bale token (`getMe`) and sends a fixed test message |
| `python bale_cli.py latest` | Re-sends the newest stored notification to Bale; reads the database read-only and changes nothing |
| `python migrate_db.py` | Upgrades an existing database in place (with a backup) and prints Telegram/Bale delivery counts; creates nothing if no database exists |

---

## 🪟 Automatic Startup with Windows Task Scheduler

To start the monitor automatically when you log in:

1. Open **Task Scheduler** → **Create Task…** (not "Create Basic Task").
2. **General:** name it `Viana Monitor`. Keep "Run only when user is logged on" selected, so your VPN and network session are available.
3. **Triggers:** *At log on*, optionally with a delay of 1 minute so the network/VPN can connect first.
4. **Actions:** *Start a program*
   - Program/script: `C:\path\to\viana-monitor\.venv\Scripts\pythonw.exe`
   - Add arguments: `main.py`
   - Start in: `C:\path\to\viana-monitor`
5. **Settings:** set "If the task is already running" to **Do not start a new instance**. (The monitor also protects itself with a lock, so a duplicate copy exits harmlessly.)
6. Save, then right-click the task → **Run** to test it, and check `logs\viana.log`.

To stop it, run `.\stop.cmd` (and disable the task if you don't want it to start at the next logon).

---

## 🧪 Testing

The test suite uses fake Viana/Telegram/Bale servers and a temporary database — no network and no real credentials are needed:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

It covers notification extraction and processing, the baseline/pending/sent database behaviour, session expiry and re-login rules, Telegram and Bale delivery failures and independent retries, the database migration to per-provider status, and the monitor loop's behaviour when Viana or a provider is down.

---

## 🔧 Troubleshooting

| Problem | What to check |
|---|---|
| `Set VIANA_USERNAME and VIANA_PASSWORD in the .env file` | `.env` exists in the project folder, values are filled in, and the single quotes are kept |
| Login failed / OTP or CAPTCHA mentioned | Log in to Viana in your browser first. The monitor deliberately never retries a rejected login or tries to bypass OTP/CAPTCHA; fix the cause, then restart it |
| `Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env` | Both values are required for `main.py`; see the chat-ID steps above |
| "Cannot reach Telegram. Is the VPN on?" | Telegram is unreachable: turn the VPN on, or set `TELEGRAM_PROXY` (e.g. `socks5h://127.0.0.1:10808`) |
| Chat not found | Send `/start` to your bot, then re-run `telegram_cli.py chat-id` and update `.env` |
| "Bale is enabled but not fully configured" in the log | Set both `BALE_BOT_TOKEN` and `BALE_CHAT_ID`. Until then Bale messages accumulate as `pending` and are sent once it is configured |
| Bale messages never arrive, Telegram works | Check `BALE_ENABLED='true'`, run `bale_cli.py test`, and confirm you sent `/start` to the Bale bot. Notifications saved while Bale was disabled are marked `baseline` for Bale and are never sent to it |
| Viana login returns HTTP 429 | The monitor treats it as temporary, logs a warning, and retries on the next cycle instead of stopping |
| "The monitor is already running" | Another copy is active. Stop it with `.\stop.cmd` before starting a new one |
| Nothing is sent after the first run | That is expected: the first sync is a silent baseline. Only notifications that arrive afterwards are sent |
| `Incomplete first fetch, nothing saved` | The first download did not return every notification, so nothing was stored (a missed old item would later look "new"). Just run it again |
| Checks seem slower than configured | `POLL_INTERVAL_SECONDS` has a 60-second minimum, and each cycle also takes time to fetch and send |

Logs are written to `logs\viana.log` (rotated at 1 MB, 3 backups kept).

---

## 🔐 Security Considerations

- **`.env` contains your real password and bot token.** It is excluded by `.gitignore` — never commit it, paste it into issues, or share screenshots of it. If a token ever leaks, revoke it immediately with @BotFather (`/revoke`) and create a new one.
- The **SQLite database** (`data/viana.db`) contains your notification history, and the reports from `check_notifications.py` contain raw notification text. Both live in the git-ignored `data/` folder; treat them as private.
- Logs redact the password, both bot tokens, and the proxy value, and provider errors never include a token — but still avoid publishing raw logs.
- Use the monitor **only with your own account**, keep the poll interval reasonable (the 60-second minimum exists for a reason), and respect your university's acceptable-use rules.
- The Viana endpoints used here are the same ones the LMS website itself calls; they are not a documented public API and may change without notice.

---

## 📚 Documentation

- [Architecture and execution flow](docs/architecture.md) — components, the check/send cycle, retry and re-login rules, and failure behaviour
- [Configuration guide](docs/configuration.md) — every `.env` variable and the full Telegram bot setup
- [Bale guide](docs/bale.md) — optional Bale delivery: setup, commands, and behaviour
- [Database structure](docs/database.md) — SQLite schema and the baseline → pending → sent lifecycle
- [Development notes](docs/development.md) — running tests and adding support for new notification types

---

## ⚠️ Limitations

- Unofficial integration: if Viana changes its login or notification API, this project may need updating.
- No OTP/CAPTCHA handling, by design — those require a human in a browser.
- Delivers to one Telegram chat and optionally one private Bale chat; text and links only.
- `start.cmd` / `stop.cmd` and the Task Scheduler setup are Windows-specific; `main.py` itself runs on any platform with Python.
- Notification types other than the 12 verified ones are delivered with a generic label until their wording is confirmed.

---

## 🔮 Future Improvements

- Label additional Viana operation types as their wording is confirmed from real notifications
- Optional delivery to a Telegram/Bale group or channel in addition to private chats
- A small status command showing the last check time and pending count

---

## 📄 License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
