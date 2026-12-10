"""Customizable runtime, scheduling, scraping, and GUI parameters for Promo Monitor Bot.

Edit values directly in this file or through the 'Parameters' tab in the desktop GUI.
"""

# --- Scheduling & Auto-Monitor ---
SEARCH_INTERVAL_MINUTES = 20
CUSTOM_SCHEDULE_CRON = ''
AUTO_RUN_IN_GUI = False

# --- Deduplication & Retention ---
RETENTION_DAYS = 7
HISTORY_PRUNE_DAYS = 30
PRICE_DROP_RENOTIFY_PERCENT = 5.0

# --- Notifications & Alert Limits ---
NOTIFICATION_CHANNEL = 'telegram'
MAX_ALERTS_PER_RUN = 15
SEND_OVERFLOW_NOTICE = True
TELEGRAM_MIN_INTERVAL_SECONDS = 1.0
TELEGRAM_RETRY_MAX_WAIT_SECONDS = 30
DISABLE_WEB_PAGE_PREVIEW = False

# --- HTTP & Collector Defaults ---
REQUEST_TIMEOUT_SECONDS = 15
HTTP_MAX_RETRIES = 2
HTTP_RETRY_BACKOFF_FACTOR = 0.6
DEFAULT_USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
DEFAULT_ACCEPT_LANGUAGE = 'pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7'
KABUM_DEFAULT_PAGE_SIZE = 100
KABUM_INCLUDE_UNAVAILABLE = False
VERIFY_STOCK_BEFORE_ALERT = True
STRICT_STOCK_VERIFICATION = True
MAX_TELEGRAM_POST_AGE_HOURS = 24

# --- Paths, Logging & GUI ---
CONFIG_PATH = 'config/targets.yaml'
STATE_PATH = 'data/seen_offers.json'
FIXTURE_PATH = 'fixtures/sample_offers.json'
GUI_APPEARANCE_MODE = 'dark'
GUI_WINDOW_WIDTH = 1160
GUI_WINDOW_HEIGHT = 760
LOG_LEVEL = 'INFO'
