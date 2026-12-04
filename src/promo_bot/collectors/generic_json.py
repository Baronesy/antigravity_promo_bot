"""Generic JSON endpoint collector configured via dot-path field mappings."""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from promo_bot.collectors.base import BaseCollector
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, parse_brl_price


def _extract_path(obj: Any, path: str | None) -> Any:
    if not path:
        return obj
    current = obj
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list) and part.isdigit():
            idx = int(part)
            current = current[idx] if 0 <= idx < len(current) else None
        else:
            return None
        if current is None:
            return None
    return current


class GenericJsonCollector(BaseCollector):
    """Collects deals from any JSON API by mapping dot-path fields."""

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        params = source.params or {}
        url = str(params.get("url") or "").strip()
        if not url:
            raise ValueError(f"Source '{source.name}' (json) requires 'url'.")

        headers = params.get("headers") if isinstance(params.get("headers"), dict) else None
        resp = self.get_session().get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()

        items = _extract_path(payload, params.get("items_path"))
        if not isinstance(items, list):
            raise ValueError(f"Source '{source.name}': items_path did not return a list.")

        fields = params.get("fields") or {}
        base_url = str(params.get("base_url") or url).strip()
        offers: list[Offer] = []

        for item in items:
            if not isinstance(item, dict):
                continue
            title = str(_extract_path(item, fields.get("title", "title")) or "").strip()
            raw_link = str(_extract_path(item, fields.get("url", "url")) or "").strip()
            if not title or not raw_link:
                continue

            full_url = urljoin(base_url, raw_link)
            raw_id = _extract_path(item, fields.get("id", "id"))
            price = parse_brl_price(_extract_path(item, fields.get("price", "price")))
            ref_price = parse_brl_price(_extract_path(item, fields.get("reference_price", "reference_price")))
            store = _extract_path(item, fields.get("store", "store"))
            coupon = _extract_path(item, fields.get("coupon", "coupon"))

            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id(source.name, str(raw_id) if raw_id else None, full_url),
                        source_name=source.name,
                        title=title,
                        price=price,
                        reference_price=ref_price,
                        discount_percent=None,
                        url=full_url,
                        store=str(store).strip() if store else None,
                        coupon=str(coupon).strip() if coupon else None,
                        available=True,
                    )
                )
            )

        return offers
