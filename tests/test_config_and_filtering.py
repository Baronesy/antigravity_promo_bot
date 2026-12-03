from pathlib import Path
import pytest

from promo_bot.config import config_from_dict, load_config, save_config
from promo_bot.filtering import match_offer_rules, offer_matches_rule
from promo_bot.models import AppConfig, AppSettings, FilterRule, Offer, SourceConfig


def _sample_offer(**overrides) -> Offer:
    base = dict(
        offer_id="kabum:1",
        source_name="kabum_hardware",
        title="Placa de Vídeo RTX 4060 Gaming OC 8GB GDDR6",
        price=1899.90,
        reference_price=2399.90,
        discount_percent=20.8,
        url="https://www.kabum.com.br/produto/1",
        store="KaBuM!",
        available=True,
    )
    base.update(overrides)
    return Offer(**base)


def test_config_save_and_load_roundtrip(tmp_path: Path):
    cfg = AppConfig(
        settings=AppSettings(retention_days=10, price_drop_renotify_percent=7.5, max_alerts_per_run=20),
        sources=[SourceConfig(name="kabum_hw", type="kabum", enabled=True, params={"mode": "category", "category": "hardware"})],
        rules=[
            FilterRule(
                id="gpu_rtx",
                name="Placas RTX",
                category="Hardware PC Gamer",
                enabled=True,
                any_keywords=["rtx 4060", "rtx 4070"],
                exclude_keywords=["notebook"],
                max_price=4000.0,
            )
        ],
    )
    target_file = tmp_path / "targets.yaml"
    save_config(cfg, target_file)
    loaded = load_config(target_file)

    assert loaded.settings.retention_days == 10
    assert loaded.settings.price_drop_renotify_percent == 7.5
    assert len(loaded.sources) == 1
    assert loaded.sources[0].params["category"] == "hardware"
    assert len(loaded.rules) == 1
    assert loaded.rules[0].any_keywords == ["rtx 4060", "rtx 4070"]
    assert loaded.rules[0].max_price == 4000.0


def test_config_validation_rejects_missing_rule_id():
    with pytest.raises(ValueError):
        config_from_dict({"rules": [{"name": "Sem ID"}]})


def test_filtering_case_and_accent_insensitive_and_exclusions():
    rule = FilterRule(
        id="r1",
        name="RTX 4060",
        any_keywords=["placa de video", "rtx 4060"],
        all_keywords=["rtx", "4060"],
        exclude_keywords=["notebook", "laptop"],
        min_price=1200.0,
        max_price=2200.0,
        min_discount_percent=10.0,
    )
    assert offer_matches_rule(_sample_offer(), rule) is True
    assert offer_matches_rule(_sample_offer(title="Notebook Gamer RTX 4060 16GB"), rule) is False
    assert offer_matches_rule(_sample_offer(price=2500.0), rule) is False
    assert offer_matches_rule(_sample_offer(price=900.0), rule) is False
    assert offer_matches_rule(_sample_offer(discount_percent=5.0), rule) is False
    assert offer_matches_rule(_sample_offer(available=False), rule) is False


def test_filtering_sources_and_require_price():
    rule = FilterRule(
        id="r_src",
        name="Air Fryer",
        category="Outros Produtos",
        sources=["promobit_geral"],
        any_keywords=["air fryer"],
        max_price=400.0,
        require_price=True,
    )
    assert offer_matches_rule(
        _sample_offer(source_name="promobit_geral", title="Air Fryer Mondial 4L", price=299.0),
        rule,
    ) is True
    assert offer_matches_rule(
        _sample_offer(source_name="kabum_hardware", title="Air Fryer Mondial 4L", price=299.0),
        rule,
    ) is False
    assert offer_matches_rule(
        _sample_offer(source_name="promobit_geral", title="Air Fryer Mondial 4L", price=None),
        rule,
    ) is False

    rule_no_price = FilterRule(
        id="r_np",
        name="Air Fryer sem preço",
        any_keywords=["air fryer"],
        max_price=400.0,
        require_price=False,
    )
    assert offer_matches_rule(
        _sample_offer(source_name="promobit_geral", title="Air Fryer Mondial 4L", price=None),
        rule_no_price,
    ) is True


def test_match_offer_rules_skips_disabled():
    rules = [
        FilterRule(id="off", name="Desativada", enabled=False, any_keywords=["rtx 4060"]),
        FilterRule(id="on", name="Ativada", enabled=True, any_keywords=["rtx 4060"]),
    ]
    matched = match_offer_rules(_sample_offer(), rules)
    assert [r.id for r in matched] == ["on"]
