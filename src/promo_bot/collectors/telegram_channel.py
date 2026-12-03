"""Coletor para canais públicos do Telegram via versão web (t.me/s/<canal>)."""

from __future__ import annotations

import re
from bs4 import BeautifulSoup, Tag

from promo_bot.collectors.base import BaseCollector, decode_utf8_response
from promo_bot.models import Offer, SourceConfig
from promo_bot.normalize import finalize_offer, make_stable_offer_id, normalize_text, parse_brl_price

_COUPON_RE = re.compile(r"cupom\s*:?\s*([A-Z0-9_-]{3,25})", re.IGNORECASE)
_KNOWN_STORES = {
    "PATOLOCO": "Patoloco",
    "KABUM": "KaBuM!",
    "TERABYTE": "Terabyte",
    "PICHAU": "Pichau",
    "AMAZON": "Amazon",
    "SHOPEE": "Shopee",
    "ALIEXPRESS": "AliExpress",
    "MERCADO LIVRE": "Mercado Livre",
    "MAGALU": "Magalu",
    "GIGANTEC": "Gigantec",
    "FGTEC": "FGTEC",
    "GK INFOSTORE": "GK Infostore",
}
_NOISE_LINES = {
    "voltou!",
    "voltou",
    "lancamento!",
    "lancamento",
    "cyber week!!",
    "cyber week",
    "#anuncio",
    "anuncio",
    "(anuncio)",
    "oferta relampago",
}
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
_PRIORITY_LINK_CONTEXTS = ("link do produto", "compre aqui", "link da oferta", "pegue aqui", "aproveite aqui")
_IGNORE_LINK_CONTEXTS = ("resgate", "cupom", "cupons", "grupo de ofertas", "entre no nosso grupo")


def _clean_text_lines(txt_el: Tag) -> list[str]:
    """Extrai linhas visíveis preservando quebras <br> e removendo emojis isolados."""
    for br in txt_el.find_all("br"):
        br.replace_with("\n")
    raw = txt_el.get_text("\n")
    lines: list[str] = []
    for line in raw.splitlines():
        cleaned = " ".join(line.replace("\xa0", " ").split())
        if cleaned and any(ch.isalnum() for ch in cleaned):
            lines.append(cleaned)
    return lines


def _pick_offer_url(txt_el: Tag, fallback_url: str) -> str:
    """Escolhe o link do produto ignorando hashtags, imagens e convites de grupo."""
    candidates: list[tuple[str, str]] = []
    for anchor in txt_el.select("a[href]"):
        href = (anchor.get("href") or "").strip()
        if not href.startswith("http"):
            continue
        lower = href.lower()
        if "t.me/" in lower or "chat.whatsapp" in lower or "canalofertas" in lower:
            continue
        if any(lower.split("?", 1)[0].endswith(ext) for ext in _IMAGE_EXTS):
            continue

        prev_text = ""
        prev = anchor.previous_sibling
        if prev is not None:
            prev_text = normalize_text(str(prev))[-60:]
        candidates.append((href, prev_text))

    if not candidates:
        return fallback_url

    for href, ctx in candidates:
        if any(marker in ctx for marker in _PRIORITY_LINK_CONTEXTS):
            return href

    non_coupon = [href for href, ctx in candidates if not any(bad in ctx for bad in _IGNORE_LINK_CONTEXTS)]
    return non_coupon[0] if non_coupon else candidates[0][0]


def _extract_title_and_store(lines: list[str], fallback_store: str | None) -> tuple[str, str | None]:
    """Monta título limpo a partir das linhas descritivas anteriores ao preço/link."""
    store = fallback_store
    useful: list[str] = []

    for line in lines:
        norm = normalize_text(line)
        if not norm or norm in _NOISE_LINES:
            continue
        if norm.startswith("http") or norm.startswith("entre no nosso"):
            continue
        if any(norm.startswith(m) for m in ("r$", "cupom", "resgate", "link do produto", "compre aqui", "estoque limitado", "ou parcelado")):
            break

        # Remove prefixo de loja tipo "PATOLOCO | Placa..." ou "SHOPEE | Placa..."
        if "|" in line and not useful:
            first, rest = line.split("|", 1)
            first_key = normalize_text(first).upper()
            if first_key in _KNOWN_STORES:
                if store is None:
                    store = _KNOWN_STORES[first_key]
                line = rest.strip()
                norm = normalize_text(line)
                if not norm:
                    continue

        # Se a linha inteira é o nome da loja antes do título
        if norm.upper() in _KNOWN_STORES and not useful:
            if store is None:
                store = _KNOWN_STORES[norm.upper()]
            continue

        # Remove sufixo de preço embutido no título (ex.: "Monitor ... - R$ 4.589,23" ou "por R$4.364,02")
        cut_line = re.split(r"\s*(?:[-–|]\s*|\bpor\s+)?R\$\s*\d", line, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        if cut_line.startswith("Oferta a partir de"):
            break
        if cut_line and any(ch.isalnum() for ch in cut_line):
            useful.append(cut_line)
        if "R$" in line or len(" ".join(useful)) >= 110:
            break

    title = " ".join(useful).strip(" -–|:")
    return title, store


class TelegramChannelCollector(BaseCollector):
    """Coleta ofertas publicadas em canais públicos de Telegram via t.me/s/<canal>."""

    BASE_URL = "https://t.me/s/{channel}"

    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        params = source.params or {}
        channel = str(params.get("channel") or "").strip().lstrip("@")
        url = str(params.get("url") or "").strip()
        if not url:
            if not channel:
                raise ValueError(f"Fonte '{source.name}' (telegram_channel) requer 'channel' ou 'url'.")
            url = self.BASE_URL.format(channel=channel)

        resp = self.get_session().get(url, timeout=timeout)
        resp.raise_for_status()
        soup = BeautifulSoup(decode_utf8_response(resp), "html.parser")

        header_el = soup.select_one(".tgme_channel_info_header_title")
        channel_title = " ".join(header_el.stripped_strings) if header_el else (channel or source.name)
        fixed_store = str(params.get("store") or "").strip() or None

        offers: list[Offer] = []
        for wrap in soup.select(".tgme_widget_message_wrap"):
            msg_el = wrap.select_one(".tgme_widget_message")
            txt_el = wrap.select_one(".tgme_widget_message_text")
            if not txt_el:
                continue

            post_id = (msg_el.get("data-post") or "").strip() if msg_el else ""
            fallback_url = f"https://t.me/{post_id}" if post_id else url

            lines = _clean_text_lines(txt_el)
            if not lines:
                continue

            full_text = "\n".join(lines)
            title, store = _extract_title_and_store(lines, fixed_store)
            if not title or len(title) < 6:
                continue

            price = None
            if "R$" in full_text:
                price = parse_brl_price(full_text[full_text.find("R$") :])

            coupon_match = _COUPON_RE.search(full_text)
            coupon = coupon_match.group(1).strip() if coupon_match else None
            # Evita falso positivo caso o texto seja "Cupom: Resgate..."
            if coupon and coupon.lower() in {"resgate", "disponivel", "no", "na", "da", "do", "pagina"}:
                coupon = None

            offer_url = _pick_offer_url(txt_el, fallback_url)
            offers.append(
                finalize_offer(
                    Offer(
                        offer_id=make_stable_offer_id("tg", post_id or None, offer_url),
                        source_name=source.name,
                        title=title,
                        price=price,
                        reference_price=None,
                        discount_percent=None,
                        url=offer_url,
                        store=store or channel_title,
                        coupon=coupon,
                        available=True,
                    )
                )
            )

        return offers
