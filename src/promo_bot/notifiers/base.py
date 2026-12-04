"""Base notifier contract and deal message HTML formatting helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
import html

from promo_bot.models import MatchedOffer


class NotificationError(RuntimeError):
    """Safe notification error that never exposes secret tokens."""


def format_brl_currency(value: float | None) -> str:
    """Formats a float as Brazilian Real currency (e.g. R$ 1.799,90)."""
    if value is None:
        return "Price unavailable"
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def format_offer_html(matched: MatchedOffer) -> str:
    """Formats an eligible deal as escaped HTML ready for Telegram Bot API."""
    offer = matched.offer
    header = (
        "📉 <b>Price Drop Detected!</b>"
        if matched.is_price_drop
        else "🔥 <b>New Deal Found!</b>"
    )

    lines = [header, "", f"📦 <b>{html.escape(offer.title)}</b>"]

    price_text = format_brl_currency(offer.price)
    extras: list[str] = []
    if matched.is_price_drop and matched.previous_price is not None:
        extras.append(f"was {format_brl_currency(matched.previous_price)}")
    elif offer.reference_price is not None and offer.price is not None and offer.reference_price > offer.price:
        extras.append(f"from {format_brl_currency(offer.reference_price)}")
    if offer.discount_percent is not None:
        pct = int(offer.discount_percent) if offer.discount_percent.is_integer() else offer.discount_percent
        extras.append(f"-{pct}%")

    if extras:
        lines.append(f"💰 <b>Price:</b> {html.escape(price_text)} ({html.escape(' • '.join(extras))})")
    else:
        lines.append(f"💰 <b>Price:</b> {html.escape(price_text)}")

    store_label = offer.store or offer.source_name
    if offer.store and offer.store.lower() != offer.source_name.lower():
        store_desc = f"{offer.store} (via {offer.source_name})"
    else:
        store_desc = store_label
    lines.append(f"🏪 <b>Store:</b> {html.escape(store_desc)}")

    if offer.coupon:
        lines.append(f"🎟️ <b>Coupon:</b> <code>{html.escape(offer.coupon)}</code>")

    rules_str = ", ".join(matched.matched_rules) if matched.matched_rules else "General"
    lines.append(f"🎯 <b>Rule:</b> {html.escape(rules_str)}")

    safe_url = html.escape(offer.url, quote=True)
    lines.append(f'🔗 <a href="{safe_url}">Open deal</a>')
    return "\n".join(lines)


class BaseNotifier(ABC):
    """Pluggable contract for alert delivery channels (Telegram, future WhatsApp, etc.)."""

    @abstractmethod
    def send_offer(self, matched: MatchedOffer) -> None:
        """Sends an alert for an eligible offer."""

    @abstractmethod
    def send_notice(self, text: str) -> None:
        """Sends a plain informational notice."""

    @abstractmethod
    def send_test_message(self) -> None:
        """Sends a test message to verify channel credentials."""
