"""Collector for Pelando via SSR HTML (/recentes and /busca/{query})."""

from __future__ import annotations

import re
from urllib.parse import quote, urljoin, urlparse
from bs4 import BeautifulSoup, Tag

from promo_bot.collectors.base import BaseCollector, decode_utf8_response
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, parse_brl_price

_IGNORE_LINK_TEXTS = {"ver promocao", "ver promoção", "ver mais", "ir para a loja", "copiar link", "whatsapp"}
_STORE_RE = re.compile(r"Vendido por\s*\|\s*([^|]+)", re.IGNORECASE)


def _find_card_container(anchor: Tag) -> Tag:
    """Walks up the DOM until finding the single-deal card container holding the price."""
    current: Tag | None = anchor.parent if isinstance(anchor.parent, Tag) else None
    best = current or anchor
    for _ in range(6):
        if current is None:
            break
        text = current.get_text(" ", strip=True)
        # Stop before walking up into the multi-deal feed wrapper
        distinct_deals = {a.get("href") for a in current.select("a[href*='/d/']") if a.get("href")}
        if len(distinct_deals) > 1:
            break
        best = current
        if "R$" in text:
            break
        current = current.parent if isinstance(current.parent, Tag) else None
    return best


class PelandoCollector(BaseCollector):
    """Collects deals from Pelando via recent feed or keyword search."""

    BASE_URL = "https://www.pelando.com.br"

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        params = source.params or {}
        if params.get("url"):
            target_url = str(params["url"]).strip()
        elif str(params.get("mode", "recent")).strip().lower() == "search":
            query = str(params.get("query", "")).strip()
            if not query:
                raise ValueError(f"Source '{source.name}' (pelando search) requires 'query'.")
            target_url = f"{self.BASE_URL}/busca/{quote(query)}"
        else:
            target_url = f"{self.BASE_URL}/recentes"

        resp = self.get_session().get(target_url, timeout=timeout)
        resp.raise_for_status()

        html = decode_utf8_response(resp)
        soup = BeautifulSoup(html, "html.parser")

        offers: list[Offer] = []
        seen_urls: set[str] = set()

        for anchor in soup.select("a[href*='/d/']"):
            href = (anchor.get("href") or "").strip()
            if not href:
                continue
            full_url = urljoin(self.BASE_URL, href)
            if full_url in seen_urls:
                continue

            title = " ".join(anchor.get_text(" ", strip=True).split())
            if not title or len(title) < 6 or title.lower() in _IGNORE_LINK_TEXTS:
                continue

            seen_urls.add(full_url)
            card = _find_card_container(anchor)
            card_pipe = " | ".join(" ".join(s.split()) for s in card.stripped_strings)

            price = None
            if "R$" in card_pipe:
                # Slice from the first 'R$' to avoid capturing model numbers in the title
                idx = card_pipe.find("R$")
                price = parse_brl_price(card_pipe[idx:])

            store = None
            store_match = _STORE_RE.search(card_pipe)
            if store_match:
                candidate = store_match.group(1).strip()
                if candidate and "R$" not in candidate:
                    store = candidate

            slug = urlparse(full_url).path.rstrip("/").split("/")[-1]
            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id("pelando", slug or None, full_url),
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
