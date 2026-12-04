<p align="center">
  <img src="assets/antigravity_logo.png" alt="Antigravity Promo Bot" width="128" />
</p>

<h1 align="center">Antigravity Promo Bot</h1>

<p align="center">
  <strong>Python • Telegram Alerts • Modern CustomTkinter Desktop GUI • GitHub Actions 24/7</strong>
</p>

A lightweight, fault-isolated deal monitoring bot designed to run automatically in the cloud via **GitHub Actions** (without keeping your PC powered on) or locally through a modern **sidebar-driven CustomTkinter desktop GUI**. Pre-configured for **Brazilian PC Gaming Hardware** deals (GPUs, CPUs, NVMe SSDs, DDR4/DDR5 RAM, and high-refresh Monitors), while supporting **any product category** via custom YAML rules.

---

## Key Features

- **24 Built-in Hybrid Sources (No Headless Browser Required):**
  - **KaBuM!** (`kabum`): Official catalog & search JSON API (categories for hardware, GPUs, CPUs, SSDs, RAM, Monitors + keyword search).
  - **MeuPC.net** (`meupc`): Hardware price-comparison aggregator with 90-day median reference pricing.
  - **Public Telegram Deal Channels** (`telegram_channel` via `t.me/s/`): **Pichau Official** (`@pichauofertas`), **Terabyte Official** (`@terabyteshopoficial`), **Guiga GPUs** (`@guigapromos`), **Peperaio GPU Alerts** (`@ofertagpu`), **Peperaio Hardware** (`@peperaiohardware`), **Bench Promos** (`@BenchPromos`), and **Adrenaline Deals** (`@ofertasadrenaline`).
  - **Direct Hardware Retailers** (`html`): **Patoloco** and **FGTEC** (Pix price, regular price, out-of-stock filtering).
  - **Deal Aggregators:** **Promobit** (`promobit`) and **Pelando** (`pelando` recent + Ryzen/RTX/NVMe/Monitor searches).
  - **Generic Adapters:** Configurable **RSS/Atom** (`rss`), **JSON dot-path** (`json`), **CSS-selector HTML** (`html`), and **Local Fixture** (`fixture`).
- **Centralized `parameters.py` + GUI Sync:**
  - Configure search intervals, custom cron schedules, deduplication retention, price-drop thresholds, alert caps, HTTP retries/timeouts, and GUI preferences in [`parameters.py`](parameters.py) or visually in the **Parameters** tab.
  - Saving in the GUI automatically updates `.github/workflows/monitor.yml` cron timing and `config/targets.yaml` defaults.
- **Smart Deduplication (`data/seen_offers.json`):**
  - Prevents duplicate alerts within the retention window (`RETENTION_DAYS`), re-notifies automatically on significant price drops (`PRICE_DROP_RENOTIFY_PERCENT`), and prunes stale entries (`HISTORY_PRUNE_DAYS`).
- **Modern Desktop Control Panel (`CustomTkinter` + `Pillow`):**
  - Sidebar-driven interface with custom **Antigravity Promo Bot** emblem and Windows taskbar icon, dark/light theme switcher, live activity progress bar, non-intrusive toast notifications, and 6 dedicated views: **Dashboard** (live run, dry-run, fixture test, **Auto-Monitor** timer, deal cards, live console), **Rules** (quick-enable toggles + grouped editor), **Sources** (smart type-specific fields + live per-source test), **History**, **Parameters**, and **Settings** (3-step Telegram onboarding, one-click Chat ID detection, and Git/GitHub sync).
- **Security & Fault Isolation:**
  - `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are never hardcoded or committed (`.env` is gitignored; cloud runs use GitHub Secrets) and are automatically scrubbed (`[REDACTED]`) from all logs and HTTP error tracebacks.
  - Every source and every alert delivery runs inside an isolated `try/except` block so one failing store never breaks the cycle.

---

## Project Structure

```text
├── parameters.py                  # All customizable runtime, schedule, HTTP, and GUI constants
├── app.py                         # Desktop GUI Python entrypoint
├── launch_gui.bat                 # Windows one-click GUI launcher
├── config/targets.yaml            # Deal sources and filtering rules (decoupled from code)
├── data/seen_offers.json          # Persistent deduplication history (Git-versioned)
├── fixtures/sample_offers.json    # Deterministic offline sample deals for testing
├── .github/workflows/monitor.yml  # Scheduled & manual GitHub Actions workflow
├── src/promo_bot/
│   ├── parameters_manager.py      # AST-safe loader/writer + cron & workflow sync
│   ├── config.py                  # YAML loader/validator/writer
│   ├── filtering.py               # Accent- & case-insensitive keyword/price/discount matcher
│   ├── state.py                   # Atomic JSON store + conflict-free Git merge helper
│   ├── normalize.py               # BRL price parser, URL canonicalizer, stable IDs
│   ├── engine.py                  # Fault-isolated monitoring cycle orchestrator
│   ├── git_sync.py                # Safe git pull/merge, push, and gh secret upload
│   ├── cli.py                     # CLI (`run`, `setup`, `test-telegram`, `sync-schedule`, `gui`)
│   ├── collectors/                # Source collector implementations & registry
│   ├── notifiers/                 # Pluggable BaseNotifier + TelegramNotifier
│   └── gui/                       # CustomTkinter app & 6 tab modules
└── tests/                         # Automated pytest suite
```

---

## Quick Start

### 1. Local Setup (Windows / Python 3.11+)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
```

### 2. Configure Telegram Credentials

1. Message **`@BotFather`** on Telegram, run `/newbot`, and copy your **Bot Token**.
2. Open a chat with your new bot and send `/start`.
3. Double-click **`launch_gui.bat`** (or run `.\.venv\Scripts\python.exe app.py`), open the **Settings** tab:
   - Paste your `TELEGRAM_BOT_TOKEN`.
   - Click **Detect Chat ID** to fill in `TELEGRAM_CHAT_ID` automatically.
   - Click **Save to .env**, then **Send Test Telegram Alert**.

*(CLI alternative: `.\.venv\Scripts\python.exe -m promo_bot setup`.)*

### 3. Deploy to GitHub Actions (24/7 Cloud Monitoring)

1. Push this repository to a public GitHub repository (or use `gh repo create --public --source=. --push`).
2. In the GUI **Settings** tab, click **Upload Secrets to Actions** (uses `gh secret set` via stdin without exposing tokens).
3. Whenever you edit rules, sources, or `parameters.py` in the GUI, click **Publish Rules & Parameters** to push changes to GitHub.
4. You can also trigger a manual cloud test anytime in **GitHub → Actions → Promo Monitor → Run workflow** (with optional `dry_run`, `send_test_alert`, and `use_fixture` flags).

---

## `parameters.py` Reference

You can edit [`parameters.py`](parameters.py) directly or use the **Parameters** tab in the GUI:

| Parameter | Default | Description |
|---|---|---|
| `SEARCH_INTERVAL_MINUTES` | `30` | Monitoring interval in minutes (minimum `5`). Drives GUI Auto-Monitor and generates the GitHub Actions UTC cron when `CUSTOM_SCHEDULE_CRON` is empty. |
| `CUSTOM_SCHEDULE_CRON` | `""` | Optional 5-field UTC cron override (e.g. `"0 */2 * * *"`). Overrides `SEARCH_INTERVAL_MINUTES` for GitHub Actions when set. |
| `AUTO_RUN_IN_GUI` | `False` | Automatically enables the GUI **Auto-Monitor** timer when opening the desktop app. |
| `RETENTION_DAYS` | `7` | Days before an already-notified offer can trigger a repeat alert. |
| `HISTORY_PRUNE_DAYS` | `30` | Maximum age (days) before old entries are pruned from `data/seen_offers.json`. |
| `PRICE_DROP_RENOTIFY_PERCENT` | `5.0` | Minimum percentage drop required to re-alert an offer within the retention window. |
| `NOTIFICATION_CHANNEL` | `"telegram"` | Active delivery channel (`telegram`). |
| `MAX_ALERTS_PER_RUN` | `15` | Safety cap on alerts sent in a single cycle (sorted by price drop, discount %, and price). |
| `SEND_OVERFLOW_NOTICE` | `True` | Sends a short Telegram summary when matches exceed `MAX_ALERTS_PER_RUN`. |
| `TELEGRAM_MIN_INTERVAL_SECONDS` | `0.5` | Minimum pacing delay between consecutive Telegram messages. |
| `TELEGRAM_RETRY_MAX_WAIT_SECONDS` | `30` | Maximum wait cap when honoring Telegram HTTP `429 retry_after`. |
| `DISABLE_WEB_PAGE_PREVIEW` | `False` | Disables link preview cards inside Telegram alert messages. |
| `REQUEST_TIMEOUT_SECONDS` | `15` | HTTP request timeout per source/request. |
| `HTTP_MAX_RETRIES` | `2` | Automatic retries for transient `5xx`/network errors. |
| `HTTP_RETRY_BACKOFF_FACTOR` | `0.6` | Exponential backoff factor between HTTP retries. |
| `DEFAULT_USER_AGENT` | Chrome UA | User-Agent header used by HTTP collectors. |
| `DEFAULT_ACCEPT_LANGUAGE` | `"pt-BR,pt;..."` | `Accept-Language` header used by HTTP collectors. |
| `KABUM_DEFAULT_PAGE_SIZE` | `40` | Default items per request when `page_size` is omitted on a `kabum` source. |
| `KABUM_INCLUDE_UNAVAILABLE` | `False` | Whether `kabum` sources include out-of-stock products by default. |
| `CONFIG_PATH` | `"config/targets.yaml"` | Default rules and sources file path. |
| `STATE_PATH` | `"data/seen_offers.json"` | Default seen-offers state file path. |
| `FIXTURE_PATH` | `"fixtures/sample_offers.json"` | Default offline fixture JSON path. |
| `GUI_APPEARANCE_MODE` | `"dark"` | Desktop GUI theme (`"dark"`, `"light"`, or `"system"`). |
| `GUI_WINDOW_WIDTH` / `HEIGHT` | `1160` / `760` | Initial desktop GUI window dimensions. |
| `LOG_LEVEL` | `"INFO"` | Logging verbosity (`"DEBUG"`, `"INFO"`, `"WARNING"`, `"ERROR"`). |

---

## CLI Commands & Testing

```powershell
# Run full automated test suite
.\.venv\Scripts\pytest.exe -v

# Dry-run against local fixture data (no Telegram alerts, no state changes)
.\.venv\Scripts\python.exe -m promo_bot run --fixture fixtures/sample_offers.json --dry-run

# Live dry-run across all 24 enabled hardware sources
.\.venv\Scripts\python.exe -m promo_bot run --dry-run

# Seed current matches as seen without sending alerts (useful when adding broad rules)
.\.venv\Scripts\python.exe -m promo_bot run --seed-baseline

# Sync .github/workflows/monitor.yml cron from parameters.py
.\.venv\Scripts\python.exe -m promo_bot sync-schedule
```
