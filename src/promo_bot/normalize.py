"""Normalization helpers for text, BRL prices, canonical URLs, and offers."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import re
import unicodedata
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from promo_bot.models import Offer

_TRACKING_PARAM_PREFIXES = ("utm_",)
_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "ref",
    "source",
    "mc_cid",
    "mc_eid",
    "yclid",
    "igshid",
}

_EXPLICIT_BRL_RE = re.compile(
    r"R\$\s*(\d{1,3}(?:\.\d{3})*,\d{1,2}|\d{1,3}(?:\.\d{3})+|\d+(?:[.,]\d{1,2})?)",
    re.IGNORECASE,
)

_CURRENCY_NUMBER_RE = re.compile(
    r"(?:R\$\s*)?(\d{1,3}(?:\.\d{3})*,\d{1,2}|\d{1,3}(?:\.\d{3})+|\d+(?:[.,]\d{1,2})?)",
    re.IGNORECASE,
)


def normalize_text(text: str) -> str:
    """Lowercases text, strips diacritics, and collapses whitespace."""
    if not text:
        return ""
    nfd = unicodedata.normalize("NFD", str(text))
    without_accents = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return " ".join(without_accents.lower().split())


def parse_brl_price(value: Any) -> float | None:
    """Extracts a positive float price from numeric values or BRL/EN currency strings."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        num = round(float(value), 2)
        return num if num > 0 else None

    raw = str(value).strip()
    if not raw:
        return None

    match = _EXPLICIT_BRL_RE.search(raw) or _CURRENCY_NUMBER_RE.search(raw)
    if not match:
        return None

    token = match.group(1)
    if "," in token and "." in token:
        # e.g. "1.799,90" -> "1799.90"
        cleaned = token.replace(".", "").replace(",", ".")
    elif "," in token:
        # e.g. "21,20" -> "21.20"
        cleaned = token.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):
        # e.g. "5.699" (thousand separator without cents, common on Pelando)
        cleaned = token.replace(".", "")
    else:
        # e.g. "599.99" or "1500"
        cleaned = token

    try:
        parsed = round(float(cleaned), 2)
    except ValueError:
        return None
    return parsed if parsed > 0 else None


def canonicalize_url(url: str) -> str:
    """Normalizes scheme/host and strips tracking query parameters."""
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not any(k.lower().startswith(p) for p in _TRACKING_PARAM_PREFIXES)
        and k.lower() not in _TRACKING_PARAMS
    ]
    clean_query = urlencode(filtered_params, doseq=True)
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return urlunparse((scheme, netloc, path, "", clean_query, ""))


def make_stable_offer_id(prefix: str, raw_id: str | None, canonical_url: str) -> str:
    """Builds a stable offer identifier prefixed by source/platform."""
    clean_prefix = normalize_text(prefix).replace(" ", "_") or "item"
    if raw_id is not None and str(raw_id).strip():
        return f"{clean_prefix}:{str(raw_id).strip()}"
    digest = hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()[:16]
    return f"{clean_prefix}:{digest}"


def utc_now_iso() -> str:
    """Returns current UTC timestamp in ISO-8601 format without microseconds."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def finalize_offer(offer: Offer) -> Offer:
    """Standardizes canonical URL, reference price, discount percentage, and timestamp."""
    clean_url = canonicalize_url(offer.url)
    price = round(offer.price, 2) if offer.price is not None and offer.price > 0 else None
    ref_price = (
        round(offer.reference_price, 2)
        if offer.reference_price is not None and offer.reference_price > 0
        else None
    )
    if price is not None and ref_price is not None and ref_price <= price:
        ref_price = None

    discount = offer.discount_percent
    if discount is not None:
        discount = round(float(discount), 1)
        if discount <= 0:
            discount = None
    if discount is None and price is not None and ref_price is not None and ref_price > price:
        discount = round(((ref_price - price) / ref_price) * 100.0, 1)

    return replace(
        offer,
        title=" ".join(offer.title.split()),
        price=price,
        reference_price=ref_price,
        discount_percent=discount,
        url=clean_url,
        store=offer.store.strip() if offer.store else None,
        coupon=offer.coupon.strip() if offer.coupon else None,
        fetched_at=offer.fetched_at or utc_now_iso(),
    )
