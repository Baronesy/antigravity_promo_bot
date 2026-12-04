"""Generic HTML page collector using configurable CSS selectors."""

from __future__ import annotations

from urllib.parse import urljoin
from bs4 import BeautifulSoup

from promo_bot.collectors.base import BaseCollector, decode_utf8_response
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, normalize_text, parse_brl_price


class GenericHtmlCollector(BaseCollector):
    """Collects deals from lightweight HTML pages via CSS selectors."""

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        params = source.params or {}
        url = str(params.get("url") or "").strip()
        item_sel = str(params.get("item_selector") or "").strip()
        title_sel = str(params.get("title_selector") or "").strip()
        link_sel = str(params.get("link_selector") or title_sel).strip()
        price_sel = str(params.get("price_selector") or "").strip()
        ref_price_sel = str(params.get("reference_price_selector") or "").strip()
        store_sel = str(params.get("store_selector") or "").strip()
        fixed_store = str(params.get("store") or "").strip() or None
        base_url = str(params.get("base_url") or url).strip()
        exclude_terms = [
            normalize_text(str(t))
            for t in (params.get("exclude_text_contains") or [])
            if normalize_text(str(t))
        ]

        if not url or not item_sel or not title_sel:
            raise ValueError(
                f"Source '{source.name}' (html) requires 'url', 'item_selector', and 'title_selector'."
            )

        resp = self.get_session().get(url, timeout=timeout)
        resp.raise_for_status()
        soup = BeautifulSoup(decode_utf8_response(resp), "html.parser")

        offers: list[Offer] = []
        for block in soup.select(item_sel):
            if exclude_terms:
                block_norm = normalize_text(block.get_text(" ", strip=True))
                if any(term in block_norm for term in exclude_terms):
                    continue

            title_el = block.select_one(title_sel)
            link_el = block.select_one(link_sel) if link_sel else title_el
            if not title_el or not link_el:
                continue

            title = " ".join(title_el.get_text(" ", strip=True).split())
            href = (link_el.get("href") or "").strip()
            if not title or not href:
                continue

            full_url = urljoin(base_url, href)
            price = None
            if price_sel:
                price_el = block.select_one(price_sel)
                if price_el:
                    price = parse_brl_price(price_el.get_text(" ", strip=True))

            ref_price = None
            if ref_price_sel:
                ref_el = block.select_one(ref_price_sel)
                if ref_el:
                    ref_price = parse_brl_price(ref_el.get_text(" ", strip=True))

            store = fixed_store
            if store_sel:
                store_el = block.select_one(store_sel)
                if store_el:
                    store = " ".join(store_el.get_text(" ", strip=True).split()) or fixed_store

            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id(source.name, None, full_url),
                        source_name=source.name,
                        title=title,
                        price=price,
                        reference_price=ref_price,
                        discount_percent=None,
                        url=full_url,
                        store=store,
                        available=True,
                    )
                )
            )

        return offers
