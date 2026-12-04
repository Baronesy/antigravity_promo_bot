"""Collector for MeuPC.net hardware price comparison deals (meupc.net/ofertas)."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

from promo_bot.collectors.base import BaseCollector, decode_utf8_response
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, parse_brl_price

_PCT_RE = re.compile(r"-?\s*(\d+(?:[.,]\d+)?)\s*%")


class MeuPcCollector(BaseCollector):
    """Collects curated PC hardware deals from MeuPC.net."""

    DEFAULT_URL = "https://meupc.net/ofertas"

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        url = str((source.params or {}).get("url") or self.DEFAULT_URL).strip()
        resp = self.get_session().get(url, timeout=timeout)
        resp.raise_for_status()

        soup = BeautifulSoup(decode_utf8_response(resp), "html.parser")
        offers: list[Offer] = []

        for card in soup.select(".card"):
            title_link = card.select_one("h3.title a[href]")
            price_el = card.select_one("a.preco")
            if not title_link or not price_el:
                continue

            title = " ".join(title_link.get_text(" ", strip=True).split())
            href = (title_link.get("href") or "").strip()
            if not title or not href:
                continue

            full_url = urljoin(url, href)
            price = parse_brl_price(price_el.get_text(" ", strip=True))

            store_el = card.select_one("p.uppertitle")
            store = " ".join(store_el.get_text(" ", strip=True).split()) if store_el else None

            discount = None
            disc_el = card.select_one("span.tag.is-danger")
            if disc_el:
                m = _PCT_RE.search(disc_el.get_text(" ", strip=True))
                if m:
                    discount = float(m.group(1).replace(",", "."))

            ref_price = None
            for strong in card.select("strong"):
                label = strong.get_text(" ", strip=True).lower()
                if "mediana" in label and strong.parent:
                    ref_price = parse_brl_price(strong.parent.get_text(" ", strip=True))
                    if ref_price:
                        break

            path_parts = [p for p in urlparse(full_url).path.split("/") if p]
            raw_id = path_parts[1] if len(path_parts) >= 2 and path_parts[0] == "peca" else None

            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id("meupc", raw_id, full_url),
                        source_name=source.name,
                        title=title,
                        price=price,
                        reference_price=ref_price,
                        discount_percent=discount,
                        url=full_url,
                        store=store,
                        available=True,
                    )
                )
            )

        return offers
