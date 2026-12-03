"""Interface base de notificadores e formatação de mensagens."""

from __future__ import annotations

from abc import ABC, abstractmethod
import html

from promo_bot.models import MatchedOffer


class NotificationError(RuntimeError):
    """Erro seguro ao enviar uma notificação (sem expor segredos)."""


def format_brl_currency(value: float | None) -> str:
    """Formata float em moeda brasileira (ex.: R$ 1.799,90)."""
    if value is None:
        return "Preço não informado"
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def format_offer_html(matched: MatchedOffer) -> str:
    """Formata uma oferta elegível em HTML seguro para Telegram."""
    offer = matched.offer
    header = "📉 <b>Queda de Preço Detectada!</b>" if matched.is_price_drop else "🔥 <b>Nova Promoção Encontrada!</b>"

    lines = [header, "", f"📦 <b>{html.escape(offer.title)}</b>"]

    price_text = format_brl_currency(offer.price)
    extras: list[str] = []
    if matched.is_price_drop and matched.previous_price is not None:
        extras.append(f"antes {format_brl_currency(matched.previous_price)}")
    elif offer.reference_price is not None and offer.price is not None and offer.reference_price > offer.price:
        extras.append(f"de {format_brl_currency(offer.reference_price)}")
    if offer.discount_percent is not None:
        pct = int(offer.discount_percent) if offer.discount_percent.is_integer() else offer.discount_percent
        extras.append(f"-{pct}%")

    if extras:
        lines.append(f"💰 <b>Preço:</b> {html.escape(price_text)} ({html.escape(' • '.join(extras))})")
    else:
        lines.append(f"💰 <b>Preço:</b> {html.escape(price_text)}")

    store_label = offer.store or offer.source_name
    if offer.store and offer.store.lower() != offer.source_name.lower():
        store_desc = f"{offer.store} (via {offer.source_name})"
    else:
        store_desc = store_label
    lines.append(f"🏪 <b>Loja:</b> {html.escape(store_desc)}")

    if offer.coupon:
        lines.append(f"🎟️ <b>Cupom:</b> <code>{html.escape(offer.coupon)}</code>")

    rules_str = ", ".join(matched.matched_rules) if matched.matched_rules else "Geral"
    lines.append(f"🎯 <b>Regra:</b> {html.escape(rules_str)}")

    safe_url = html.escape(offer.url, quote=True)
    lines.append(f'🔗 <a href="{safe_url}">Abrir oferta</a>')
    return "\n".join(lines)


class BaseNotifier(ABC):
    """Contrato abstrato para canais de alerta (Telegram, futuro WhatsApp, etc.)."""

    @abstractmethod
    def send_offer(self, matched: MatchedOffer) -> None:
        """Envia alerta de uma oferta elegível."""

    @abstractmethod
    def send_notice(self, text: str) -> None:
        """Envia mensagem informativa simples."""

    @abstractmethod
    def send_test_message(self) -> None:
        """Envia mensagem de teste para validar credenciais."""
