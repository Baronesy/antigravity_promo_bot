"""Collector for KaBuM!'s official public catalog and search JSON API."""

from __future__ import annotations

from urllib.parse import quote, quote_plus

from promo_bot.collectors.base import BaseCollector
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, parse_brl_price


class KabumCollector(BaseCollector):
    """Collects deals from KaBuM! catalog v2 API endpoints."""

    CATEGORY_URL = "https://servicespub.prod.api.aws.grupokabum.com.br/catalog/v2/products-by-category/{category}"
    SEARCH_URL = "https://servicespub.prod.api.aws.grupokabum.com.br/catalog/v2/products"

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        params = source.params or {}
        mode = str(params.get("mode", "category")).strip().lower()
        page_size = int(params.get("page_size", self._parameters.kabum_default_page_size))
        sort = str(params.get("sort", "most_searched")).strip()
        include_unavailable = bool(
            params.get("include_unavailable", self._parameters.kabum_include_unavailable)
        )

        if mode == "search":
            query = str(params.get("query", "")).strip()
            if not query:
                raise ValueError(f"Source '{source.name}' (kabum search) requires 'query'.")
            url = (
                f"{self.SEARCH_URL}?query={quote_plus(query)}"
                f"&page_number=1&page_size={page_size}&sort={quote_plus(sort)}"
            )
        else:
            category = str(params.get("category", "hardware")).strip().strip("/")
            url = (
                f"{self.CATEGORY_URL.format(category=quote(category, safe='/'))}"
                f"?page_number=1&page_size={page_size}&facet_filters=&sort={quote_plus(sort)}"
            )

        resp = self.get_session().get(url, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("data") or []

        offers: list[Offer] = []
        for item in items:
            item_id = str(item.get("id") or "").strip()
            attrs = item.get("attributes") or {}
            available = bool(attrs.get("available", True))
            if not available and not include_unavailable:
                continue

            title = str(attrs.get("title") or "").strip()
            if not title or not item_id:
                continue

            product_slug = str(attrs.get("product_link") or "").strip().strip("/")
            canonical_url = (
                f"https://www.kabum.com.br/produto/{item_id}/{product_slug}"
                if product_slug
                else f"https://www.kabum.com.br/produto/{item_id}"
            )

            base_price = parse_brl_price(attrs.get("price"))
            discounted_price = parse_brl_price(attrs.get("price_with_discount"))
            old_price = parse_brl_price(attrs.get("old_price"))
            offer_block = attrs.get("offer") if isinstance(attrs.get("offer"), dict) else None

            price: float | None = None
            ref_price: float | None = None
            if offer_block:
                offer_disc = parse_brl_price(offer_block.get("price_with_discount"))
                offer_reg = parse_brl_price(offer_block.get("price"))
                price = offer_disc or offer_reg
                ref_price = base_price or old_price
            else:
                price = discounted_price or base_price
                ref_price = (
                    base_price
                    if (discounted_price and base_price and base_price > discounted_price)
                    else old_price
                )

            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id("kabum", item_id, canonical_url),
                        source_name=source.name,
                        title=title,
                        price=price,
                        reference_price=ref_price,
                        discount_percent=None,
                        url=canonical_url,
                        store="KaBuM!",
                        available=available,
                    )
                )
            )

        return offers
