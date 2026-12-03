"""Coletor genérico de páginas HTML usando seletores CSS configuráveis."""

from __future__ import annotations

from urllib.parse import urljoin
from bs4 import BeautifulSoup

from promo_bot.collectors.base import BaseCollector, decode_utf8_response
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, parse_brl_price


class GenericHtmlCollector(BaseCollector):
    """Coleta ofertas de páginas HTML leves via CSS selectors."""

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        params = source.params or {}
        url = str(params.get("url") or "").strip()
        item_sel = str(params.get("item_selector") or "").strip()
        title_sel = str(params.get("title_selector") or "").strip()
        link_sel = str(params.get("link_selector") or title_sel).strip()
        price_sel = str(params.get("price_selector") or "").strip()
        store_sel = str(params.get("store_selector") or "").strip()
        base_url = str(params.get("base_url") or url).strip()

        if not url or not item_sel or not title_sel:
            raise ValueError(
                f"Fonte '{source.name}' (html) requer 'url', 'item_selector' e 'title_selector'."
            )

        resp = self.get_session().get(url, timeout=timeout)
        resp.raise_for_status()
        soup = BeautifulSoup(decode_utf8_response(resp), "html.parser")

        offers: list[Offer] = []
        for block in soup.select(item_sel):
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

            store = None
            if store_sel:
                store_el = block.select_one(store_sel)
                if store_el:
                    store = " ".join(store_el.get_text(" ", strip=True).split()) or None

            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id(source.name, None, full_url),
                        source_name=source.name,
                        title=title,
                        price=price,
                        reference_price=None,
                        discount_percent=None,
                        url=full_url,
                        store=store,
                        available=True,
                    )
                )
            )

        return offers
