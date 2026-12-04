"""Rule-based deal filtering engine for keywords, price bounds, discounts, and sources."""

from __future__ import annotations

from promo_bot.models import FilterRule, Offer
from promo_bot.normalize import normalize_text


def offer_matches_rule(offer: Offer, rule: FilterRule) -> bool:
    """Returns True when an offer satisfies every criterion of the given rule."""
    if not rule.enabled or not offer.available:
        return False

    if rule.sources and offer.source_name not in rule.sources:
        return False

    normalized_title = normalize_text(offer.title)

    if rule.any_keywords:
        norm_any = [normalize_text(kw) for kw in rule.any_keywords if normalize_text(kw)]
        if norm_any and not any(kw in normalized_title for kw in norm_any):
            return False

    if rule.all_keywords:
        norm_all = [normalize_text(kw) for kw in rule.all_keywords if normalize_text(kw)]
        if not all(kw in normalized_title for kw in norm_all):
            return False

    if rule.exclude_keywords:
        norm_excl = [normalize_text(kw) for kw in rule.exclude_keywords if normalize_text(kw)]
        if any(kw in normalized_title for kw in norm_excl):
            return False

    has_price_bounds = rule.min_price is not None or rule.max_price is not None
    if offer.price is None:
        if rule.require_price and has_price_bounds:
            return False
    else:
        if rule.min_price is not None and offer.price < rule.min_price:
            return False
        if rule.max_price is not None and offer.price > rule.max_price:
            return False

    if rule.min_discount_percent is not None:
        if offer.discount_percent is None or offer.discount_percent < rule.min_discount_percent:
            return False

    return True


def match_offer_rules(offer: Offer, rules: list[FilterRule]) -> list[FilterRule]:
    """Returns all enabled rules matched by the offer."""
    return [rule for rule in rules if offer_matches_rule(offer, rule)]
