# SPEC: Deal Monitor Bot (GitHub Actions + Python)

## 1. Objective

Monitor deal/price sources on scheduled intervals via GitHub Actions (without requiring a local machine to stay powered on), filter items according to configurable rules, and send alerts only for new/eligible promotions while preventing duplicate notifications.

## 2. Scope

### In Scope

- Periodic collection from configured sources (e.g., JSON APIs, SSR pages, public Telegram deal channels, RSS feeds, or lightweight HTML pages).
- Data normalization (title, current price, reference price / discount when available, canonical URL, and stable unique identifier).
- Filtering rules based on keywords, maximum/minimum price, minimum discount, and excluded terms.
- Persistent state tracking for deduplication across scheduled runs.
- Alert delivery through a configured notification channel (Telegram Bot API, with pluggable notifier interface).
- Structured execution logs and per-source fault isolation (one failing source must not abort the remaining sources).
- Easy-to-use desktop GUI that runs the monitor and manages rules, sources, parameters, history, and GitHub sync.

### Out of Scope (v1)

- Automated purchasing, checkout, or authenticated store logins.
- High-frequency real-time scraping (intervals shorter than 5–10 minutes).
- Heavy headless browser scraping (`Playwright`/`Selenium`) in v1.

## 3. Inputs and Outputs

- **Inputs:**
  - Targets and filtering rules (`config/targets.yaml`).
  - Customizable runtime/schedule/HTTP/GUI settings (`parameters.py`).
  - Environment secrets (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`).
  - History of already notified offers (`data/seen_offers.json`).
  - Interactive user prompts when credentials are needed (`cli.py setup` or GUI).
- **Outputs:**
  - Formatted alert messages sent to the notification channel with title, price, store, coupon, matched rule, and link.
  - Updated notified-items state (with timestamp, last price, and unique key).
  - Workflow summary in logs (sources evaluated, matched items, new alerts sent, per-source errors).

## 4. Business Rules and Behavior

- **Deduplication:** an item with the same `offer_id` must not trigger a new alert while inside the configured retention window, unless its price drops by at least the configured threshold.
- **Fault isolation:** timeouts, HTTP 429/5xx, or temporary HTML layout changes in one source must be caught, logged, and skipped without aborting the entire run.
- **Secret security:** tokens and private IDs must never be hardcoded or printed in logs or tracebacks.
- **Scheduling:** periodic execution via `on.schedule` (UTC cron) plus manual `workflow_dispatch` trigger for testing.

## 5. Acceptance Criteria

- [x] Target sources and filtering rules are decoupled from application code.
- [x] Running locally against simulated/fixture data validates filtering, deduplication, and message formatting.
- [x] Triggering the GitHub Actions workflow manually (`workflow_dispatch`) succeeds with zero auth errors and sends a valid test alert.
- [x] A consecutive run with identical items sends zero duplicate alerts.
- [x] When a source fails intentionally (e.g., invalid path/URL), the run logs the failure and completes the remaining sources cleanly.
