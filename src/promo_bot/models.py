"""Modelos de dados centrais do Bot Monitor de Promoções."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Offer:
    """Representa uma oferta coletada e normalizada de uma fonte."""

    offer_id: str
    source_name: str
    title: str
    price: float | None
    reference_price: float | None
    discount_percent: float | None
    url: str
    store: str | None = None
    coupon: str | None = None
    available: bool = True
    fetched_at: str = ""


@dataclass(slots=True)
class SourceConfig:
    """Configuração de uma fonte de coleta de ofertas."""

    name: str
    type: str
    enabled: bool = True
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class FilterRule:
    """Regra de filtragem para selecionar ofertas elegíveis."""

    id: str
    name: str
    category: str = "Geral"
    enabled: bool = True
    sources: list[str] = field(default_factory=list)
    any_keywords: list[str] = field(default_factory=list)
    all_keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    min_price: float | None = None
    max_price: float | None = None
    min_discount_percent: float | None = None
    require_price: bool = True


@dataclass(slots=True)
class AppSettings:
    """Configurações globais de execução e retenção."""

    retention_days: int = 7
    price_drop_renotify_percent: float = 5.0
    request_timeout_seconds: int = 15
    max_alerts_per_run: int = 15
    notification_channel: str = "telegram"


@dataclass(slots=True)
class AppConfig:
    """Configuração completa carregada de targets.yaml."""

    settings: AppSettings
    sources: list[SourceConfig]
    rules: list[FilterRule]


@dataclass(slots=True)
class MatchedOffer:
    """Oferta elegível que casou com uma ou mais regras."""

    offer: Offer
    matched_rules: list[str]
    is_price_drop: bool = False
    previous_price: float | None = None


@dataclass(slots=True)
class SourceResult:
    """Resultado isolado da coleta de uma única fonte."""

    source_name: str
    source_type: str
    ok: bool
    offers_count: int = 0
    error: str | None = None
    duration_ms: int = 0


@dataclass(slots=True)
class RunSummary:
    """Resumo consolidado de um ciclo completo de execução."""

    started_at: str
    finished_at: str
    dry_run: bool
    sources_ok: int
    sources_failed: int
    total_collected: int
    total_matched: int
    duplicates_skipped: int
    alerts_sent: int
    alerts_failed: int
    alerts_deferred: int
    source_results: list[SourceResult]
    matched_offers: list[MatchedOffer]
