from pathlib import Path
import pytest
import requests

from promo_bot.collectors.base import build_http_session
from promo_bot.models import AppSettings
from promo_bot.parameters_manager import (
    BotParameters,
    DEFAULT_ACCEPT_LANGUAGE,
    DEFAULT_USER_AGENT,
    apply_parameters_to_settings,
    load_parameters,
    minutes_to_cron,
    save_parameters,
    update_workflow_cron,
)


def test_load_parameters_returns_defaults_when_file_missing(tmp_path: Path):
    params = load_parameters(tmp_path)
    assert params.search_interval_minutes == 30
    assert params.retention_days == 7
    assert params.max_alerts_per_run == 15
    assert params.gui_appearance_mode == "dark"


def test_save_and_load_parameters_roundtrip_and_workflow_sync(tmp_path: Path):
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    wf_file = wf_dir / "monitor.yml"
    wf_file.write_text("on:\n  schedule:\n    - cron: '*/30 * * * *'\n", encoding="utf-8")

    custom = BotParameters(
        search_interval_minutes=15,
        auto_run_in_gui=True,
        retention_days=14,
        history_prune_days=45,
        price_drop_renotify_percent=7.5,
        max_alerts_per_run=25,
        send_overflow_notice=False,
        telegram_min_interval_seconds=1.2,
        telegram_retry_max_wait_seconds=20,
        disable_web_page_preview=True,
        request_timeout_seconds=20,
        http_max_retries=3,
        http_retry_backoff_factor=0.8,
        kabum_default_page_size=50,
        kabum_include_unavailable=True,
        gui_appearance_mode="light",
        gui_window_width=1280,
        gui_window_height=800,
        log_level="DEBUG",
    )
    out_path = save_parameters(custom, tmp_path, sync_workflow=True)
    assert out_path.exists()

    # Ensure generated parameters.py is valid Python syntax
    compile(out_path.read_text(encoding="utf-8"), str(out_path), "exec")

    loaded = load_parameters(tmp_path)
    assert loaded.search_interval_minutes == 15
    assert loaded.auto_run_in_gui is True
    assert loaded.retention_days == 14
    assert loaded.history_prune_days == 45
    assert loaded.price_drop_renotify_percent == 7.5
    assert loaded.max_alerts_per_run == 25
    assert loaded.send_overflow_notice is False
    assert loaded.telegram_min_interval_seconds == 1.2
    assert loaded.disable_web_page_preview is True
    assert loaded.kabum_default_page_size == 50
    assert loaded.kabum_include_unavailable is True
    assert loaded.gui_appearance_mode == "light"
    assert loaded.log_level == "DEBUG"

    assert "- cron: '*/15 * * * *'" in wf_file.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("minutes", "custom", "expected"),
    [
        (5, "", "*/5 * * * *"),
        (3, "", "*/5 * * * *"),
        (30, "", "*/30 * * * *"),
        (60, "", "0 * * * *"),
        (120, "", "0 */2 * * *"),
        (360, "", "0 */6 * * *"),
        (1440, "", "0 0 * * *"),
        (30, "0 9,21 * * *", "0 9,21 * * *"),
    ],
)
def test_minutes_to_cron(minutes: int, custom: str, expected: str):
    assert minutes_to_cron(minutes, custom) == expected


def test_minutes_to_cron_rejects_invalid_custom_expression():
    with pytest.raises(ValueError):
        minutes_to_cron(30, "*/10 * *")


def test_update_workflow_cron_and_apply_settings(tmp_path: Path):
    wf = tmp_path / "monitor.yml"
    wf.write_text("on:\n  schedule:\n    - cron: '*/30 * * * *'\n", encoding="utf-8")
    assert update_workflow_cron(wf, "0 */2 * * *") is True
    assert update_workflow_cron(wf, "0 */2 * * *") is False
    assert "- cron: '0 */2 * * *'" in wf.read_text(encoding="utf-8")

    settings = apply_parameters_to_settings(
        BotParameters(retention_days=12, max_alerts_per_run=9),
        AppSettings(),
    )
    assert settings.retention_days == 12
    assert settings.max_alerts_per_run == 9


def test_http_session_headers_are_strings_not_slot_descriptors():
    session = build_http_session()
    assert isinstance(session.headers["User-Agent"], str)
    assert isinstance(session.headers["Accept-Language"], str)
    assert session.headers["User-Agent"] == DEFAULT_USER_AGENT
    assert session.headers["Accept-Language"] == DEFAULT_ACCEPT_LANGUAGE
    prepared = session.prepare_request(
        requests.Request("POST", "https://api.telegram.org/botx/sendMessage", json={"text": "hi"})
    )
    assert isinstance(prepared.headers["User-Agent"], str)


def test_normalized_empty_headers_fallback_to_strings():
    norm = BotParameters(default_user_agent="", default_accept_language="").normalized()
    assert isinstance(norm.default_user_agent, str) and norm.default_user_agent == DEFAULT_USER_AGENT
    assert isinstance(norm.default_accept_language, str) and norm.default_accept_language == DEFAULT_ACCEPT_LANGUAGE
