import logging
from pathlib import Path
from unittest.mock import MagicMock
import pytest
import requests

from promo_bot.config import load_config
from promo_bot.engine import run_cycle
from promo_bot.models import AppConfig, AppSettings, FilterRule, MatchedOffer, Offer, SourceConfig
from promo_bot.notifiers.base import BaseNotifier, NotificationError, format_brl_currency, format_offer_html
from promo_bot.notifiers.telegram import TelegramNotifier, detect_telegram_chat_id


def test_format_offer_html_escapes_special_chars_and_shows_price_drop():
    matched = MatchedOffer(
        offer=Offer(
            offer_id="kabum:1",
            source_name="kabum_hardware",
            title='Placa RTX 4060 <8GB> & "OC"',
            price=1799.90,
            reference_price=2299.90,
            discount_percent=21.7,
            url="https://www.kabum.com.br/produto/1",
            store="KaBuM!",
            coupon="PROMO<10>",
        ),
        matched_rules=["Placas RTX"],
        is_price_drop=True,
        previous_price=2000.0,
    )
    assert format_brl_currency(1799.90) == "R$ 1.799,90"
    msg = format_offer_html(matched)
    assert "Queda de Preço Detectada" in msg
    assert "&lt;8GB&gt; &amp;" in msg
    assert "PROMO&lt;10&gt;" in msg
    assert "R$ 1.799,90" in msg
    assert "R$ 2.000,00" in msg


def test_telegram_notifier_redacts_token_on_http_error_and_handles_429(caplog, monkeypatch):
    secret = "999999:SUPER_SECRET_TOKEN_XYZ"
    monkeypatch.setattr("time.sleep", lambda *_args, **_kwargs: None)

    resp_429 = MagicMock()
    resp_429.status_code = 429
    resp_429.json.return_value = {"ok": False, "parameters": {"retry_after": 0}}

    resp_ok = MagicMock()
    resp_ok.status_code = 200
    resp_ok.json.return_value = {"ok": True}

    session = MagicMock()
    session.post.side_effect = [resp_429, resp_ok]

    notifier = TelegramNotifier(bot_token=secret, chat_id="12345", session=session, min_interval_seconds=0.0)
    notifier.send_test_message()
    assert session.post.call_count == 2

    # Agora testa falha HTTP garantindo que o segredo não vaza na exceção nem no log
    err_resp = MagicMock()
    err_resp.status_code = 401
    err_resp.text = "Unauthorized"
    http_err = requests.HTTPError(f"401 Client Error for url: https://api.telegram.org/bot{secret}/sendMessage", response=err_resp)
    err_resp.raise_for_status.side_effect = http_err
    session.post.side_effect = [err_resp]

    with caplog.at_level(logging.ERROR):
        with pytest.raises(NotificationError) as exc_info:
            notifier.send_test_message()

    assert secret not in str(exc_info.value)
    assert secret not in caplog.text


def test_detect_telegram_chat_id():
    session = MagicMock()
    resp = MagicMock()
    resp.status_code = 200
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {
        "ok": True,
        "result": [
            {"update_id": 1, "message": {"chat": {"id": 551199, "type": "private", "first_name": "Barão", "username": "baron"}}}
        ],
    }
    session.get.return_value = resp
    chats = detect_telegram_chat_id("123:abc", session=session)
    assert chats == [{"chat_id": "551199", "label": "Barão (@baron)", "type": "private"}]


class _MemoryNotifier(BaseNotifier):
    def __init__(self, fail_offer_ids: set[str] | None = None):
        self.sent: list[MatchedOffer] = []
        self.notices: list[str] = []
        self.fail_offer_ids = fail_offer_ids or set()

    def send_offer(self, matched: MatchedOffer) -> None:
        if matched.offer.offer_id in self.fail_offer_ids:
            raise NotificationError("falha simulada")
        self.sent.append(matched)

    def send_notice(self, text: str) -> None:
        self.notices.append(text)

    def send_test_message(self) -> None:
        self.notices.append("TEST")


def _fixture_test_config() -> AppConfig:
    return AppConfig(
        settings=AppSettings(max_alerts_per_run=15),
        sources=[],
        rules=[
            FilterRule(
                id="gpu_rtx",
                name="Placas de Vídeo RTX",
                any_keywords=["rtx 4060", "rtx 4070"],
                exclude_keywords=["notebook", "laptop"],
                max_price=4200.0,
            ),
            FilterRule(
                id="cpu_gamer",
                name="Processadores Ryzen",
                any_keywords=["ryzen 7 5700x3d"],
                max_price=2800.0,
            ),
            FilterRule(
                id="ssd_nvme",
                name="SSD NVMe",
                any_keywords=["ssd nvme"],
                max_price=700.0,
            ),
            FilterRule(
                id="ram_gamer",
                name="Memória RAM",
                any_keywords=["ddr5"],
                max_price=650.0,
                require_price=True,
            ),
            FilterRule(
                id="monitor_gamer",
                name="Monitor Gamer",
                any_keywords=["monitor gamer", "180hz"],
                max_price=1600.0,
            ),
            FilterRule(
                id="outros_off",
                name="Outros Desativada",
                enabled=False,
                any_keywords=["air fryer"],
                max_price=450.0,
            ),
        ],
    )


def test_engine_fixture_deduplication_and_multi_rule_merge(tmp_path: Path):
    cfg = _fixture_test_config()
    state_file = tmp_path / "seen.json"
    notifier = _MemoryNotifier()

    summary1 = run_cycle(
        config=cfg,
        state_path=state_file,
        notifier=notifier,
        dry_run=False,
        fixture_override=Path("fixtures/sample_offers.json"),
    )
    # No sample_offers.json com targets.yaml padrão:
    # - RTX 4060 MSI (1849.90) -> OK
    # - Notebook RTX 4060 -> excluído ("notebook")
    # - SSD NVMe 2TB (649.90) -> OK
    # - Ryzen 7 5700X3D (1289.00) -> OK
    # - RTX 4070 Super (4599.00) -> acima max_price (4200)
    # - Air Fryer -> regra outros_exemplo desativada
    # - Monitor 180Hz (799.00) -> OK
    # - RAM DDR5 sem preço -> require_price=True
    assert summary1.total_matched == 4
    assert summary1.alerts_sent == 4
    assert summary1.duplicates_skipped == 0
    sent_ids = {m.offer.offer_id for m in notifier.sent}
    assert sent_ids == {
        "kabum:406001",
        "promobit:329901",
        "pelando:ryzen-7-5700x3d-111",
        "pelando:monitor-lg-180hz-222",
    }

    # 2ª execução consecutiva: nenhum alerta duplicado deve ser enviado
    notifier2 = _MemoryNotifier()
    summary2 = run_cycle(
        config=cfg,
        state_path=state_file,
        notifier=notifier2,
        dry_run=False,
        fixture_override=Path("fixtures/sample_offers.json"),
    )
    assert summary2.alerts_sent == 0
    assert summary2.duplicates_skipped == 4


def test_engine_fault_isolation_and_max_alerts_cap(tmp_path: Path, monkeypatch):
    bad_fixture = tmp_path / "missing.json"
    good_fixture = Path("fixtures/sample_offers.json")

    cfg = AppConfig(
        settings=AppSettings(max_alerts_per_run=2),
        sources=[
            SourceConfig(name="fonte_quebrada", type="fixture", enabled=True, params={"path": str(bad_fixture)}),
            SourceConfig(name="fonte_boa", type="fixture", enabled=True, params={"path": str(good_fixture)}),
        ],
        rules=[
            FilterRule(id="r1", name="Regra A", any_keywords=["rtx 4060", "ssd nvme", "ryzen", "monitor"], exclude_keywords=["notebook"]),
            FilterRule(id="r2", name="Regra B", any_keywords=["rtx 4060"], exclude_keywords=["notebook"]),
        ],
    )
    state_file = tmp_path / "seen.json"
    notifier = _MemoryNotifier()

    summary = run_cycle(config=cfg, state_path=state_file, notifier=notifier, dry_run=False)
    assert summary.sources_failed == 1
    assert summary.sources_ok == 1
    # 4 elegíveis no total (RTX 4060 só 1 alerta mesmo casando Regra A + Regra B), limitados a 2
    assert summary.total_matched == 4
    assert summary.alerts_sent == 2
    assert summary.alerts_deferred == 2
    assert len(notifier.notices) == 1
    assert "2" in notifier.notices[0]


def test_engine_does_not_mark_failed_alert_as_seen(tmp_path: Path):
    cfg = _fixture_test_config()
    state_file = tmp_path / "seen.json"
    notifier = _MemoryNotifier(fail_offer_ids={"kabum:406001"})

    summary1 = run_cycle(
        config=cfg,
        state_path=state_file,
        notifier=notifier,
        dry_run=False,
        fixture_override=Path("fixtures/sample_offers.json"),
    )
    assert summary1.alerts_sent == 3
    assert summary1.alerts_failed == 1

    # Na próxima execução sem falha, apenas a que falhou antes deve ser enviada
    notifier2 = _MemoryNotifier()
    summary2 = run_cycle(
        config=cfg,
        state_path=state_file,
        notifier=notifier2,
        dry_run=False,
        fixture_override=Path("fixtures/sample_offers.json"),
    )
    assert summary2.alerts_sent == 1
    assert notifier2.sent[0].offer.offer_id == "kabum:406001"
