"""Leitura, validação e persistência de configuração YAML (config/targets.yaml)."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
from typing import Any
import yaml

from promo_bot.models import AppConfig, AppSettings, FilterRule, SourceConfig


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    raise ValueError(f"Esperada lista de strings, recebido {type(value).__name__}")


def _as_optional_float(value: Any, field_name: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Campo '{field_name}' deve ser numérico: {value!r}") from exc


def config_from_dict(data: dict[str, Any]) -> AppConfig:
    """Constrói e valida um AppConfig a partir de um dicionário YAML."""
    if not isinstance(data, dict):
        raise ValueError("Arquivo de configuração deve ser um objeto YAML/dict.")

    raw_settings = data.get("settings") or {}
    if not isinstance(raw_settings, dict):
        raise ValueError("'settings' deve ser um objeto.")

    settings = AppSettings(
        retention_days=max(1, int(raw_settings.get("retention_days", 7))),
        price_drop_renotify_percent=max(0.0, float(raw_settings.get("price_drop_renotify_percent", 5.0))),
        request_timeout_seconds=max(3, int(raw_settings.get("request_timeout_seconds", 15))),
        max_alerts_per_run=max(1, int(raw_settings.get("max_alerts_per_run", 15))),
        notification_channel=str(raw_settings.get("notification_channel", "telegram")).strip() or "telegram",
    )

    sources: list[SourceConfig] = []
    seen_source_names: set[str] = set()
    for idx, raw_source in enumerate(data.get("sources") or []):
        if not isinstance(raw_source, dict):
            raise ValueError(f"Fonte #{idx + 1} inválida.")
        name = str(raw_source.get("name", "")).strip()
        src_type = str(raw_source.get("type", "")).strip().lower()
        if not name or not src_type:
            raise ValueError(f"Fonte #{idx + 1} precisa de 'name' e 'type'.")
        if name in seen_source_names:
            raise ValueError(f"Nome de fonte duplicado: {name}")
        seen_source_names.add(name)

        params = raw_source.get("params")
        if params is None:
            # Permite também chaves inline no YAML além de params: {...}
            reserved = {"name", "type", "enabled", "params"}
            params = {k: v for k, v in raw_source.items() if k not in reserved}
        elif not isinstance(params, dict):
            raise ValueError(f"Parâmetros da fonte '{name}' devem ser um objeto.")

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
            raise ValueError(f"Regra #{idx + 1} inválida.")
        rule_id = str(raw_rule.get("id", "")).strip()
        rule_name = str(raw_rule.get("name", "")).strip()
        if not rule_id or not rule_name:
            raise ValueError(f"Regra #{idx + 1} precisa de 'id' e 'name'.")
        if rule_id in seen_rule_ids:
            raise ValueError(f"ID de regra duplicado: {rule_id}")
        seen_rule_ids.add(rule_id)

        rules.append(
            FilterRule(
                id=rule_id,
                name=rule_name,
                category=str(raw_rule.get("category", "Geral")).strip() or "Geral",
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
    """Serializa AppConfig em estrutura YAML limpa e legível."""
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


def load_config(path: str | Path) -> AppConfig:
    """Carrega e valida arquivo YAML de configuração."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Arquivo de configuração não encontrado: {cfg_path}")
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return config_from_dict(raw)


def save_config(config: AppConfig, path: str | Path) -> None:
    """Salva AppConfig atomicamente em YAML UTF-8 legível."""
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
