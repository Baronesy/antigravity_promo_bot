"""Collector for Promobit via SSR __NEXT_DATA__ embedded JSON."""

from __future__ import annotations

import json
from bs4 import BeautifulSoup

from promo_bot.collectors.base import BaseCollector, decode_utf8_response
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, parse_brl_price

_EXPIRED_STATUSES = {"EXPIRED", "ENDED", "INACTIVE", "REMOVED", "CLOSED"}


class PromobitCollector(BaseCollector):
    """Extracts offers from Promobit's Next.js SSR __NEXT_DATA__ payload."""

    DEFAULT_URL = "https://www.promobit.com.br/promocoes/informatica/"

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        url = str((source.params or {}).get("url") or self.DEFAULT_URL).strip()
        resp = self.get_session().get(url, timeout=timeout)
        resp.raise_for_status()

        html = decode_utf8_response(resp)
        soup = BeautifulSoup(html, "html.parser")
        next_script = soup.find("script", id="__NEXT_DATA__")
        if not next_script or not next_script.string:
            raise ValueError(f"Promobit: __NEXT_DATA__ block not found at {url}")

        data = json.loads(next_script.string)
        page_props = data.get("props", {}).get("pageProps", {})
        server_offers = page_props.get("serverOffers") or {}
        if isinstance(server_offers, dict):
            raw_offers = server_offers.get("offers") or []
        elif isinstance(server_offers, list):
            raw_offers = server_offers
        else:
            raw_offers = []

        offers: list[Offer] = []
        for item in raw_offers:
            status = str(item.get("offerStatusName") or "").upper()
            if status in _EXPIRED_STATUSES:
                continue

            offer_id_raw = item.get("offerId")
            title = str(item.get("offerTitle") or "").strip()
            slug = str(item.get("offerSlug") or "").strip().strip("/")
            if not title or not slug:
                continue

            canonical_url = f"https://www.promobit.com.br/oferta/{slug}"
            price = parse_brl_price(item.get("offerPrice"))
            old_price = parse_brl_price(item.get("offerOldPrice"))
            # Promobit API uses the spelling 'offerDiscontPercentage' (without 'u')
            raw_disc = item.get("offerDiscontPercentage")
            discount = float(raw_disc) if raw_disc not in (None, "", 0) else None
            store = str(item.get("storeName") or "").strip() or None
            coupon = str(item.get("offerCoupon") or "").strip() or None

            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id(
                            "promobit",
                            str(offer_id_raw) if offer_id_raw is not None else None,
                            canonical_url,
                        ),
                        source_name=source.name,
                        title=title,
                        price=price,
                        reference_price=old_price,
                        discount_percent=discount,
                        url=canonical_url,
                        store=store,
                        coupon=coupon,
                        available=True,
                    )
                )
            )

        return offers
