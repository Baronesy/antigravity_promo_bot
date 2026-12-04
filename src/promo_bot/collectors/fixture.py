"""Local JSON fixture collector for deterministic testing and offline dry-runs."""

from __future__ import annotations

import json
from pathlib import Path

from promo_bot.collectors.base import BaseCollector
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, parse_brl_price


class FixtureCollector(BaseCollector):
    """Loads simulated offers from a local JSON file."""

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        raw_path = str((source.params or {}).get("path") or "").strip()
        if not raw_path:
            raise ValueError(f"Source '{source.name}' (fixture) requires 'path'.")

        path = Path(raw_path)
        if not path.exists():
            raise FileNotFoundError(f"Fixture file not found: {path}")

        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("offers") or []
        if not isinstance(data, list):
            raise ValueError(f"Invalid fixture format (expected JSON list): {path}")

        offers: list[Offer] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            url = str(item.get("url") or "").strip()
            if not title or not url:
                continue
            oid = item.get("offer_id") or make_stable_offer_id(
                item.get("source_name") or source.name,
                item.get("raw_id"),
                url,
            )
            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=str(oid),
                        source_name=str(item.get("source_name") or source.name),
                        title=title,
                        price=parse_brl_price(item.get("price")),
                        reference_price=parse_brl_price(item.get("reference_price")),
                        discount_percent=item.get("discount_percent"),
                        url=url,
                        store=item.get("store"),
                        coupon=item.get("coupon"),
                        available=bool(item.get("available", True)),
                    )
                )
            )
        return offers
