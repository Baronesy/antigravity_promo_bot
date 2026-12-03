"""Coletor genérico de feeds RSS/Atom com timeout controlado."""

from __future__ import annotations

import feedparser

from promo_bot.collectors.base import BaseCollector, decode_utf8_response
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, parse_brl_price


class RssCollector(BaseCollector):
    """Coleta itens de qualquer feed RSS/Atom e extrai preço quando presente no texto."""

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        url = str((source.params or {}).get("url") or "").strip()
        if not url:
            raise ValueError(f"Fonte '{source.name}' (rss) requer parâmetro 'url'.")

        resp = self.get_session().get(url, timeout=timeout)
        resp.raise_for_status()

        feed = feedparser.parse(decode_utf8_response(resp))
        offers: list[Offer] = []
        for entry in getattr(feed, "entries", []) or []:
            title = str(entry.get("title") or "").strip()
            link = str(entry.get("link") or "").strip()
            if not title or not link:
                continue

            summary = str(entry.get("summary") or entry.get("description") or "")
            price = parse_brl_price(title) if "R$" in title else None
            if price is None and "R$" in summary:
                price = parse_brl_price(summary[summary.find("R$") :])

            raw_id = entry.get("id") or entry.get("guid")
            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id("rss", str(raw_id) if raw_id else None, link),
                        source_name=source.name,
                        title=title,
                        price=price,
                        reference_price=None,
                        discount_percent=None,
                        url=link,
                        store=str((source.params or {}).get("store") or "").strip() or None,
                        available=True,
                    )
                )
            )

        return offers
