"""Loader, validator, and writer for customizable parameters in parameters.py."""

from __future__ import annotations

import ast
from dataclasses import asdict, dataclass, replace
import os
from pathlib import Path
import re
import tempfile
from typing import Any

from promo_bot.models import AppSettings

_CRON_LINE_RE = re.compile(r"^(\s*-\s*cron:\s*)(['\"]).*?\2(\s*)$", re.MULTILINE)
_VALID_THEMES = {"dark", "light", "system"}
_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR"}

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
DEFAULT_ACCEPT_LANGUAGE = "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7"


@dataclass(slots=True)
class BotParameters:
    """Strongly typed representation of all constants in parameters.py."""

    # Scheduling & Auto-Monitor
    search_interval_minutes: int = 30
    custom_schedule_cron: str = ""
    auto_run_in_gui: bool = False

    # Deduplication & Retention
    retention_days: int = 7
    history_prune_days: int = 30
    price_drop_renotify_percent: float = 5.0

    # Notifications & Alert Limits
    notification_channel: str = "telegram"
    max_alerts_per_run: int = 15
    send_overflow_notice: bool = True
    telegram_min_interval_seconds: float = 0.5
    telegram_retry_max_wait_seconds: int = 30
    disable_web_page_preview: bool = False

    # HTTP & Collector Defaults
    request_timeout_seconds: int = 15
    http_max_retries: int = 2
    http_retry_backoff_factor: float = 0.6
    default_user_agent: str = DEFAULT_USER_AGENT
    default_accept_language: str = DEFAULT_ACCEPT_LANGUAGE
    kabum_default_page_size: int = 40
    kabum_include_unavailable: bool = False

    # Paths, Logging & GUI
    config_path: str = "config/targets.yaml"
    state_path: str = "data/seen_offers.json"
    fixture_path: str = "fixtures/sample_offers.json"
    gui_appearance_mode: str = "dark"
    gui_window_width: int = 1160
    gui_window_height: int = 760
    log_level: str = "INFO"

    def normalized(self) -> BotParameters:
        """Returns a sanitized copy with safe bounds enforced."""
        theme = (self.gui_appearance_mode or "dark").strip().lower()
        if theme not in _VALID_THEMES:
            theme = "dark"

        level = (self.log_level or "INFO").strip().upper()
        if level not in _VALID_LOG_LEVELS:
            level = "INFO"

        return BotParameters(
            search_interval_minutes=max(5, int(self.search_interval_minutes)),
            custom_schedule_cron=(self.custom_schedule_cron or "").strip(),
            auto_run_in_gui=bool(self.auto_run_in_gui),
            retention_days=max(1, int(self.retention_days)),
            history_prune_days=max(1, int(self.history_prune_days)),
            price_drop_renotify_percent=max(0.0, float(self.price_drop_renotify_percent)),
            notification_channel=(self.notification_channel or "telegram").strip() or "telegram",
            max_alerts_per_run=max(1, int(self.max_alerts_per_run)),
            send_overflow_notice=bool(self.send_overflow_notice),
            telegram_min_interval_seconds=max(0.0, float(self.telegram_min_interval_seconds)),
            telegram_retry_max_wait_seconds=max(0, int(self.telegram_retry_max_wait_seconds)),
            disable_web_page_preview=bool(self.disable_web_page_preview),
            request_timeout_seconds=max(3, int(self.request_timeout_seconds)),
            http_max_retries=max(0, int(self.http_max_retries)),
            http_retry_backoff_factor=max(0.0, float(self.http_retry_backoff_factor)),
            default_user_agent=(self.default_user_agent or "").strip() or DEFAULT_USER_AGENT,
            default_accept_language=(self.default_accept_language or "").strip() or DEFAULT_ACCEPT_LANGUAGE,
            kabum_default_page_size=max(1, min(100, int(self.kabum_default_page_size))),
            kabum_include_unavailable=bool(self.kabum_include_unavailable),
            config_path=(self.config_path or "config/targets.yaml").strip() or "config/targets.yaml",
            state_path=(self.state_path or "data/seen_offers.json").strip() or "data/seen_offers.json",
            fixture_path=(self.fixture_path or "fixtures/sample_offers.json").strip() or "fixtures/sample_offers.json",
            gui_appearance_mode=theme,
            gui_window_width=max(800, int(self.gui_window_width)),
            gui_window_height=max(540, int(self.gui_window_height)),
            log_level=level,
        )


def minutes_to_cron(minutes: int, custom_cron: str = "") -> str:
    """Converts a search interval in minutes (or validates custom 5-field cron) to UTC cron."""
    cleaned_custom = " ".join((custom_cron or "").split())
    if cleaned_custom:
        parts = cleaned_custom.split(" ")
        if len(parts) != 5:
            raise ValueError(
                f"Invalid cron expression '{cleaned_custom}': expected 5 space-separated fields."
            )
        return cleaned_custom

    interval = max(5, int(minutes))
    if interval < 60:
        return f"*/{interval} * * * *"
    if interval == 60:
        return "0 * * * *"
    if interval < 1440:
        hours = max(1, round(interval / 60))
        return "0 * * * *" if hours == 1 else f"0 */{hours} * * *"
    return "0 0 * * *"


def update_workflow_cron(workflow_path: str | Path, cron_expr: str) -> bool:
    """Updates the schedule cron expression inside .github/workflows/monitor.yml atomically."""
    wf_path = Path(workflow_path)
    if not wf_path.exists():
        return False

    original = wf_path.read_text(encoding="utf-8")
    updated, count = _CRON_LINE_RE.subn(rf"\g<1>'{cron_expr}'\g<3>", original, count=1)
    if count == 0 or updated == original:
        return False

    _atomic_write(wf_path, updated)
    return True


def _atomic_write(target_path: Path, content: str) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target_path.stem}_", suffix=".tmp", dir=str(target_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(tmp_name, target_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def load_parameters(base_dir: str | Path = ".") -> BotParameters:
    """Safely parses top-level constants from <base_dir>/parameters.py using ast.literal_eval."""
    param_file = Path(base_dir) / "parameters.py"
    defaults = BotParameters()
    if not param_file.exists():
        return defaults

    source = param_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(param_file))
    field_map = {name.upper(): name for name in asdict(defaults).keys()}
    parsed_values: dict[str, Any] = {}

    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            const_name = node.targets[0].id
            attr_name = field_map.get(const_name)
            if attr_name:
                try:
                    parsed_values[attr_name] = ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    continue

    return replace(defaults, **parsed_values).normalized()


def render_parameters_python(params: BotParameters) -> str:
    """Formats BotParameters as clean, human-editable Python source code."""
    p = params.normalized()
    lines = [
        '"""Customizable runtime, scheduling, scraping, and GUI parameters for Promo Monitor Bot.',
        "",
        "Edit values directly in this file or through the 'Parameters' tab in the desktop GUI.",
        '"""',
        "",
        "# --- Scheduling & Auto-Monitor ---",
        f"SEARCH_INTERVAL_MINUTES = {p.search_interval_minutes!r}",
        f"CUSTOM_SCHEDULE_CRON = {p.custom_schedule_cron!r}",
        f"AUTO_RUN_IN_GUI = {p.auto_run_in_gui!r}",
        "",
        "# --- Deduplication & Retention ---",
        f"RETENTION_DAYS = {p.retention_days!r}",
        f"HISTORY_PRUNE_DAYS = {p.history_prune_days!r}",
        f"PRICE_DROP_RENOTIFY_PERCENT = {p.price_drop_renotify_percent!r}",
        "",
        "# --- Notifications & Alert Limits ---",
        f"NOTIFICATION_CHANNEL = {p.notification_channel!r}",
        f"MAX_ALERTS_PER_RUN = {p.max_alerts_per_run!r}",
        f"SEND_OVERFLOW_NOTICE = {p.send_overflow_notice!r}",
        f"TELEGRAM_MIN_INTERVAL_SECONDS = {p.telegram_min_interval_seconds!r}",
        f"TELEGRAM_RETRY_MAX_WAIT_SECONDS = {p.telegram_retry_max_wait_seconds!r}",
        f"DISABLE_WEB_PAGE_PREVIEW = {p.disable_web_page_preview!r}",
        "",
        "# --- HTTP & Collector Defaults ---",
        f"REQUEST_TIMEOUT_SECONDS = {p.request_timeout_seconds!r}",
        f"HTTP_MAX_RETRIES = {p.http_max_retries!r}",
        f"HTTP_RETRY_BACKOFF_FACTOR = {p.http_retry_backoff_factor!r}",
        f"DEFAULT_USER_AGENT = {p.default_user_agent!r}",
        f"DEFAULT_ACCEPT_LANGUAGE = {p.default_accept_language!r}",
        f"KABUM_DEFAULT_PAGE_SIZE = {p.kabum_default_page_size!r}",
        f"KABUM_INCLUDE_UNAVAILABLE = {p.kabum_include_unavailable!r}",
        "",
        "# --- Paths, Logging & GUI ---",
        f"CONFIG_PATH = {p.config_path!r}",
        f"STATE_PATH = {p.state_path!r}",
        f"FIXTURE_PATH = {p.fixture_path!r}",
        f"GUI_APPEARANCE_MODE = {p.gui_appearance_mode!r}",
        f"GUI_WINDOW_WIDTH = {p.gui_window_width!r}",
        f"GUI_WINDOW_HEIGHT = {p.gui_window_height!r}",
        f"LOG_LEVEL = {p.log_level!r}",
        "",
    ]
    return "\n".join(lines)


def save_parameters(
    params: BotParameters,
    base_dir: str | Path = ".",
    sync_workflow: bool = True,
) -> Path:
    """Writes BotParameters atomically to <base_dir>/parameters.py and optionally syncs monitor.yml."""
    root = Path(base_dir)
    norm = params.normalized()
    cron_expr = minutes_to_cron(norm.search_interval_minutes, norm.custom_schedule_cron)
    param_path = root / "parameters.py"
    _atomic_write(param_path, render_parameters_python(norm))
    if sync_workflow:
        update_workflow_cron(root / ".github" / "workflows" / "monitor.yml", cron_expr)
    return param_path


def apply_parameters_to_settings(params: BotParameters, settings: AppSettings) -> AppSettings:
    """Synchronizes AppSettings with values from BotParameters."""
    norm = params.normalized()
    return AppSettings(
        retention_days=norm.retention_days,
        price_drop_renotify_percent=norm.price_drop_renotify_percent,
        request_timeout_seconds=norm.request_timeout_seconds,
        max_alerts_per_run=norm.max_alerts_per_run,
        notification_channel=norm.notification_channel,
    )
