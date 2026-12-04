# Design: Promo Monitor Bot (v1)

## 1. Purpose
Automatically monitor deals in the cloud via **GitHub Actions** (without keeping a local PC on), filter offers with user-editable rules — pre-seeded for **PC Gaming Hardware** while supporting **any product category** — deliver clean, deduplicated alerts via **Telegram**, and provide a **Windows desktop GUI** (`CustomTkinter`) to configure rules, sources, customizable parameters (`parameters.py`), test runs, and GitHub synchronization.

## 2. Goals, Non-Goals, and Anti-Goals
- **Goals (v1):**
  - Scheduled GitHub Actions runs (default every 30 min UTC, synced from `parameters.py`) + manual `workflow_dispatch` triggers.
  - Lightweight hybrid collection (no headless browser): **KaBuM!** JSON API, **MeuPC.net**, public **Telegram deal channels** (`t.me/s/`), **Promobit**, **Pelando**, plus generic **RSS/Atom**, **JSON**, **HTML CSS**, and **Fixture** collectors.
  - Rules and sources decoupled in `config/targets.yaml`; runtime/schedule/HTTP/GUI knobs centralized in `parameters.py`.
  - Git-versioned persistent deduplication in `data/seen_offers.json`.
  - Pluggable `BaseNotifier` architecture with `TelegramNotifier` (HTML escaped, 429 retry, token redaction, automatic `chat_id` detection).
  - Desktop GUI with 6 tabs (`Dashboard`, `Rules`, `Sources`, `History`, `Parameters`, `Settings`), optional GUI Auto-Monitor, and integrated Git/GitHub sync buttons.
- **Non-Goals (v1):**
  - Automated checkout or authenticated store logins.
  - Sub-5-minute high-frequency scraping or headless browsers (`Playwright`/`Selenium`).
  - WhatsApp delivery (deferred; notifier interface kept pluggable).
- **Anti-Goals:**
  - Leaking `TELEGRAM_BOT_TOKEN` in code, commits, logs, or HTTP tracebacks.
  - Unbounded alert spam on first run or broad rules (`MAX_ALERTS_PER_RUN`).
  - Letting one failing source crash the entire monitoring cycle.
