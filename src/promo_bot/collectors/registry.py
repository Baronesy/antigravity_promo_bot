"""Registro central de coletores por tipo de fonte."""

from __future__ import annotations

from promo_bot.collectors.base import BaseCollector
from promo_bot.collectors.fixture import FixtureCollector
from promo_bot.collectors.generic_html import GenericHtmlCollector
from promo_bot.collectors.generic_json import GenericJsonCollector
from promo_bot.collectors.kabum import KabumCollector
from promo_bot.collectors.meupc import MeuPcCollector
from promo_bot.collectors.pelando import PelandoCollector
from promo_bot.collectors.promobit import PromobitCollector
from promo_bot.collectors.rss import RssCollector
from promo_bot.collectors.telegram_channel import TelegramChannelCollector

_COLLECTORS: dict[str, type[BaseCollector]] = {
    "kabum": KabumCollector,
    "promobit": PromobitCollector,
    "pelando": PelandoCollector,
    "telegram_channel": TelegramChannelCollector,
    "meupc": MeuPcCollector,
    "rss": RssCollector,
    "json": GenericJsonCollector,
    "html": GenericHtmlCollector,
    "fixture": FixtureCollector,
}

SUPPORTED_SOURCE_TYPES = tuple(_COLLECTORS.keys())


def get_collector(source_type: str) -> BaseCollector:
    """Instancia o coletor correspondente ao tipo da fonte."""
    key = (source_type or "").strip().lower()
    cls = _COLLECTORS.get(key)
    if cls is None:
        raise ValueError(f"Tipo de fonte desconhecido: '{source_type}'. Suportados: {', '.join(SUPPORTED_SOURCE_TYPES)}")
    return cls()
