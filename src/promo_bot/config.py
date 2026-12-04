"""YAML configuration loading, validation, and atomic saving (config/targets.yaml)."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
from typing import Any, TYPE_CHECKING
import yaml

from promo_bot.models import AppConfig, AppSettings, FilterRule, SourceConfig

if TYPE_CHECKING:
    from promo_bot.parameters_manager import BotParameters


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    raise ValueError(f"Expected list of strings, got {type(value).__name__}")


def _as_optional_float(value: Any, field_name: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{field_name}' must be numeric: {value!r}") from exc


def config_from_dict(
    data: dict[str, Any],
    defaults: BotParameters | None = None,
) -> AppConfig:
    """Builds and validates an AppConfig from a parsed YAML dictionary."""
    if not isinstance(data, dict):
        raise ValueError("Configuration file must be a YAML mapping/object.")

    raw_settings = data.get("settings") or {}
    if not isinstance(raw_settings, dict):
        raise ValueError("'settings' must be a mapping/object.")

    default_retention = defaults.retention_days if defaults else 7
    default_drop = defaults.price_drop_renotify_percent if defaults else 5.0
    default_timeout = defaults.request_timeout_seconds if defaults else 15
    default_max_alerts = defaults.max_alerts_per_run if defaults else 15
    default_channel = defaults.notification_channel if defaults else "telegram"

    settings = AppSettings(
        retention_days=max(1, int(raw_settings.get("retention_days", default_retention))),
        price_drop_renotify_percent=max(0.0, float(raw_settings.get("price_drop_renotify_percent", default_drop))),
        request_timeout_seconds=max(3, int(raw_settings.get("request_timeout_seconds", default_timeout))),
        max_alerts_per_run=max(1, int(raw_settings.get("max_alerts_per_run", default_max_alerts))),
        notification_channel=str(raw_settings.get("notification_channel", default_channel)).strip() or default_channel,
    )

    sources: list[SourceConfig] = []
    seen_source_names: set[str] = set()
    for idx, raw_source in enumerate(data.get("sources") or []):
        if not isinstance(raw_source, dict):
            raise ValueError(f"Source #{idx + 1} is invalid.")
        name = str(raw_source.get("name", "")).strip()
        src_type = str(raw_source.get("type", "")).strip().lower()
        if not name or not src_type:
            raise ValueError(f"Source #{idx + 1} requires both 'name' and 'type'.")
        if name in seen_source_names:
            raise ValueError(f"Duplicate source name: {name}")
        seen_source_names.add(name)

        params = raw_source.get("params")
        if params is None:
            reserved = {"name", "type", "enabled", "params"}
            params = {k: v for k, v in raw_source.items() if k not in reserved}
        elif not isinstance(params, dict):
            raise ValueError(f"Parameters for source '{name}' must be an object.")

        sources.append(
            SourceConfig(
                name=name,
                type=src_type,
                enabled=bool(raw_source.get("enabled", True)),
                params=dict(params),
            )
        )

    rules: list[FilterRule] = []
    seen_rule_ids: set[str] = set()
    for idx, raw_rule in enumerate(data.get("rules") or []):
        if not isinstance(raw_rule, dict):
            raise ValueError(f"Rule #{idx + 1} is invalid.")
        rule_id = str(raw_rule.get("id", "")).strip()
        rule_name = str(raw_rule.get("name", "")).strip()
        if not rule_id or not rule_name:
            raise ValueError(f"Rule #{idx + 1} requires both 'id' and 'name'.")
        if rule_id in seen_rule_ids:
            raise ValueError(f"Duplicate rule ID: {rule_id}")
        seen_rule_ids.add(rule_id)

        rules.append(
            FilterRule(
                id=rule_id,
                name=rule_name,
                category=str(raw_rule.get("category", "General")).strip() or "General",
                enabled=bool(raw_rule.get("enabled", True)),
                sources=_as_str_list(raw_rule.get("sources")),
                any_keywords=_as_str_list(raw_rule.get("any_keywords")),
                all_keywords=_as_str_list(raw_rule.get("all_keywords")),
                exclude_keywords=_as_str_list(raw_rule.get("exclude_keywords")),
                min_price=_as_optional_float(raw_rule.get("min_price"), "min_price"),
                max_price=_as_optional_float(raw_rule.get("max_price"), "max_price"),
                min_discount_percent=_as_optional_float(
                    raw_rule.get("min_discount_percent"), "min_discount_percent"
                ),
                require_price=bool(raw_rule.get("require_price", True)),
            )
        )

    return AppConfig(settings=settings, sources=sources, rules=rules)


def config_to_dict(config: AppConfig) -> dict[str, Any]:
    """Serializes AppConfig into a clean YAML-ready dictionary."""
    sources_out: list[dict[str, Any]] = []
    for src in config.sources:
        entry: dict[str, Any] = {
            "name": src.name,
            "type": src.type,
            "enabled": src.enabled,
        }
        if src.params:
            entry["params"] = dict(src.params)
        sources_out.append(entry)

    rules_out: list[dict[str, Any]] = []
    for rule in config.rules:
        entry = {
            "id": rule.id,
            "name": rule.name,
            "category": rule.category,
            "enabled": rule.enabled,
        }
        if rule.sources:
            entry["sources"] = list(rule.sources)
        if rule.any_keywords:
            entry["any_keywords"] = list(rule.any_keywords)
        if rule.all_keywords:
            entry["all_keywords"] = list(rule.all_keywords)
        if rule.exclude_keywords:
            entry["exclude_keywords"] = list(rule.exclude_keywords)
        if rule.min_price is not None:
            entry["min_price"] = rule.min_price
        if rule.max_price is not None:
            entry["max_price"] = rule.max_price
        if rule.min_discount_percent is not None:
            entry["min_discount_percent"] = rule.min_discount_percent
        entry["require_price"] = rule.require_price
        rules_out.append(entry)

    return {
        "settings": {
            "retention_days": config.settings.retention_days,
            "price_drop_renotify_percent": config.settings.price_drop_renotify_percent,
            "request_timeout_seconds": config.settings.request_timeout_seconds,
            "max_alerts_per_run": config.settings.max_alerts_per_run,
            "notification_channel": config.settings.notification_channel,
        },
        "sources": sources_out,
        "rules": rules_out,
    }


def load_config(path: str | Path, defaults: BotParameters | None = None) -> AppConfig:
    """Loads and validates a YAML configuration file."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {cfg_path}")
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return config_from_dict(raw, defaults=defaults)


def save_config(config: AppConfig, path: str | Path) -> None:
    """Atomically saves AppConfig as UTF-8 YAML."""
    cfg_path = Path(path)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = yaml.safe_dump(
        config_to_dict(config),
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        indent=2,
    )
    fd, tmp_name = tempfile.mkstemp(prefix=".targets_", suffix=".tmp", dir=str(cfg_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(rendered)
        os.replace(tmp_name, cfg_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
