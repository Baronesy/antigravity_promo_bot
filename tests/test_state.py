from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from promo_bot.models import Offer
from promo_bot.state import SeenOffersStore, merge_state_dicts


def _offer(offer_id: str = "kabum:1", price: float | None = 1000.0) -> Offer:
    return Offer(
        offer_id=offer_id,
        source_name="kabum_hardware",
        title="SSD NVMe 1TB",
        price=price,
        reference_price=1200.0,
        discount_percent=16.7,
        url="https://www.kabum.com.br/produto/1",
        store="KaBuM!",
    )


def test_state_first_run_and_duplicate_block(tmp_path: Path):
    state_file = tmp_path / "seen_offers.json"
    store = SeenOffersStore(state_file)
    store.load()
    t0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

    should, is_drop, prev = store.evaluate(_offer(price=1000.0), retention_days=7, price_drop_percent=5.0, now=t0)
    assert (should, is_drop, prev) == (True, False, None)

    store.mark_notified(_offer(price=1000.0), ["SSD NVMe"], now=t0)
    store.save()

    reloaded = SeenOffersStore(state_file)
    reloaded.load()
    should2, is_drop2, prev2 = reloaded.evaluate(
        _offer(price=980.0), retention_days=7, price_drop_percent=5.0, now=t0 + timedelta(hours=1)
    )
    assert (should2, is_drop2, prev2) == (False, False, 1000.0)


def test_state_price_drop_and_retention_expiry(tmp_path: Path):
    store = SeenOffersStore(tmp_path / "seen.json")
    store.load()
    t0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    store.mark_notified(_offer(price=1000.0), ["SSD NVMe"], now=t0)

    # Queda de 6% (>= 5%) renotifica como queda de preço
    should_drop, is_drop, prev = store.evaluate(
        _offer(price=940.0), retention_days=7, price_drop_percent=5.0, now=t0 + timedelta(days=1)
    )
    assert (should_drop, is_drop, prev) == (True, True, 1000.0)

    # Após 8 dias (> 7 dias) renotifica mesmo sem queda
    should_exp, is_drop_exp, prev_exp = store.evaluate(
        _offer(price=1000.0), retention_days=7, price_drop_percent=5.0, now=t0 + timedelta(days=8)
    )
    assert (should_exp, is_drop_exp, prev_exp) == (True, False, 1000.0)


def test_state_prune_remove_and_merge(tmp_path: Path):
    store = SeenOffersStore(tmp_path / "seen.json")
    store.load()
    t0 = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)
    t_recent = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    store.mark_notified(_offer("old:1", 100.0), ["R1"], now=t0)
    store.mark_notified(_offer("new:1", 200.0), ["R1"], now=t_recent)

    removed_count = store.prune(max_age_days=30, now=t_recent + timedelta(days=1))
    assert removed_count == 1
    assert len(store.list_items()) == 1
    assert store.remove("new:1") is True
    assert store.remove("missing") is False

    local_dict = {
        "version": 1,
        "items": {
            "a:1": {"offer_id": "a:1", "last_price": 100.0, "first_seen_at": "2026-12-01T10:00:00+00:00", "last_notified_at": "2026-12-01T10:00:00+00:00"},
            "b:1": {"offer_id": "b:1", "last_price": 300.0, "first_seen_at": "2026-12-01T11:00:00+00:00", "last_notified_at": "2026-12-02T11:00:00+00:00"},
        },
    }
    remote_dict = {
        "version": 1,
        "items": {
            "a:1": {"offer_id": "a:1", "last_price": 90.0, "first_seen_at": "2026-12-01T10:00:00+00:00", "last_notified_at": "2026-12-03T10:00:00+00:00"},
            "c:1": {"offer_id": "c:1", "last_price": 500.0, "first_seen_at": "2026-12-03T09:00:00+00:00", "last_notified_at": "2026-12-03T09:00:00+00:00"},
        },
    }
    merged = merge_state_dicts(local_dict, remote_dict)
    assert set(merged["items"].keys()) == {"a:1", "b:1", "c:1"}
    assert merged["items"]["a:1"]["last_price"] == 90.0
    assert merged["items"]["a:1"]["first_seen_at"] == "2026-12-01T10:00:00+00:00"
