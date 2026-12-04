"""Core data models for Promo Monitor Bot."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Offer:
    """Normalized deal offer collected from a source."""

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
    """Configuration for a deal collector source."""

    name: str
    type: str
    enabled: bool = True
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class FilterRule:
    """Filtering rule used to select eligible deals."""

    id: str
    name: str
    category: str = "General"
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
    """Global runtime and retention settings."""

    retention_days: int = 7
    price_drop_renotify_percent: float = 5.0
    request_timeout_seconds: int = 15
    max_alerts_per_run: int = 15
    notification_channel: str = "telegram"


@dataclass(slots=True)
class AppConfig:
    """Complete configuration loaded from targets.yaml."""

    settings: AppSettings
    sources: list[SourceConfig]
    rules: list[FilterRule]


@dataclass(slots=True)
class MatchedOffer:
    """Eligible offer matched by one or more active rules."""

    offer: Offer
    matched_rules: list[str]
    is_price_drop: bool = False
    previous_price: float | None = None


@dataclass(slots=True)
class SourceResult:
    """Isolated collection result for a single source."""

    source_name: str
    source_type: str
    ok: bool
    offers_count: int = 0
    error: str | None = None
    duration_ms: int = 0


@dataclass(slots=True)
class RunSummary:
    """Aggregated summary for one complete monitoring cycle."""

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
