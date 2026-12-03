"""Orquestrador do ciclo completo de coleta, filtragem, deduplicação e alerta."""

from __future__ import annotations

import logging
from pathlib import Path
import time
from typing import Callable

from promo_bot.collectors.registry import get_collector
from promo_bot.filtering import match_offer_rules
from promo_bot.models import AppConfig, MatchedOffer, Offer, RunSummary, SourceConfig, SourceResult
from promo_bot.normalize import utc_now_iso
from promo_bot.notifiers.base import BaseNotifier
from promo_bot.state import SeenOffersStore

logger = logging.getLogger("promo_bot.engine")


def _emit(callback: Callable[[str], None] | None, msg: str) -> None:
    if callback:
        callback(msg)


def _offer_priority_key(matched: MatchedOffer) -> tuple:
    is_drop = 0 if matched.is_price_drop else 1
    discount = -(matched.offer.discount_percent or 0.0)
    price = matched.offer.price if matched.offer.price is not None else float("inf")
    return (is_drop, discount, price)


def _dedupe_collected(offers: list[Offer]) -> list[Offer]:
    """Deduplica ofertas com mesmo offer_id dentro de um mesmo ciclo mantendo o menor preço."""
    by_id: dict[str, Offer] = {}
    for offer in offers:
        existing = by_id.get(offer.offer_id)
        if existing is None:
            by_id[offer.offer_id] = offer
            continue
        new_p = offer.price if offer.price is not None else float("inf")
        old_p = existing.price if existing.price is not None else float("inf")
        if new_p < old_p:
            by_id[offer.offer_id] = offer
    return list(by_id.values())


def run_cycle(
    config: AppConfig,
    state_path: str | Path,
    notifier: BaseNotifier | None = None,
    dry_run: bool = False,
    seed_baseline: bool = False,
    fixture_override: str | Path | None = None,
    limit_override: int | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> RunSummary:
    """Executa um ciclo completo de monitoramento com isolamento de falhas."""
    started_at = utc_now_iso()
    state_file = Path(state_path)
    store = SeenOffersStore(state_file)
    store.load()

    if fixture_override is not None:
        sources_to_run = [
            SourceConfig(
                name="fixture_local",
                type="fixture",
                enabled=True,
                params={"path": str(fixture_override)},
            )
        ]
    else:
        sources_to_run = [s for s in config.sources if s.enabled]

    source_results: list[SourceResult] = []
    collected: list[Offer] = []

    for src in sources_to_run:
        t0 = time.monotonic()
        _emit(on_progress, f"Coletando fonte '{src.name}' ({src.type})...")
        try:
            collector = get_collector(src.type)
            items = collector.collect(src, timeout=config.settings.request_timeout_seconds)
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            source_results.append(
                SourceResult(
                    source_name=src.name,
                    source_type=src.type,
                    ok=True,
                    offers_count=len(items),
                    duration_ms=elapsed_ms,
                )
            )
            collected.extend(items)
            logger.info("Fonte '%s' (%s): %d itens (%d ms)", src.name, src.type, len(items), elapsed_ms)
        except Exception as exc:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            err_msg = f"{type(exc).__name__}: {exc}"
            source_results.append(
                SourceResult(
                    source_name=src.name,
                    source_type=src.type,
                    ok=False,
                    offers_count=0,
                    error=err_msg,
                    duration_ms=elapsed_ms,
                )
            )
            logger.warning("Falha isolada na fonte '%s' (%s): %s", src.name, src.type, err_msg)

    unique_offers = _dedupe_collected(collected)

    eligible: list[MatchedOffer] = []
    duplicates_skipped = 0

    for offer in unique_offers:
        matched_rules = match_offer_rules(offer, config.rules)
        if not matched_rules:
            continue
        rule_names = [r.name for r in matched_rules]
        should_notify, is_price_drop, prev_price = store.evaluate(
            offer,
            retention_days=config.settings.retention_days,
            price_drop_percent=config.settings.price_drop_renotify_percent,
        )
        if not should_notify:
            duplicates_skipped += 1
            continue
        eligible.append(
            MatchedOffer(
                offer=offer,
                matched_rules=rule_names,
                is_price_drop=is_price_drop,
                previous_price=prev_price,
            )
        )

    eligible.sort(key=_offer_priority_key)
    total_matched = len(eligible)

    alerts_sent = 0
    alerts_failed = 0
    alerts_deferred = 0
    cap = limit_override if limit_override is not None else config.settings.max_alerts_per_run
    cap = max(1, cap)

    if seed_baseline:
        for item in eligible:
            store.mark_notified(item.offer, item.matched_rules)
        store.prune(max(config.settings.retention_days * 3, 30))
        store.save()
        logger.info("Baseline inicializada: %d ofertas marcadas como vistas sem envio.", len(eligible))
    elif dry_run:
        logger.info("Modo dry-run ativo: %d ofertas elegíveis encontradas (0 enviadas).", total_matched)
    else:
        to_send = eligible[:cap]
        alerts_deferred = max(0, len(eligible) - len(to_send))

        if to_send and notifier is None:
            raise ValueError("Notificador não configurado para envio em modo ativo.")

        for item in to_send:
            try:
                _emit(on_progress, f"Enviando alerta: {item.offer.title[:60]}...")
                assert notifier is not None
                notifier.send_offer(item)
                store.mark_notified(item.offer, item.matched_rules)
                alerts_sent += 1
            except Exception as exc:
                alerts_failed += 1
                logger.error("Erro ao notificar oferta '%s': %s", item.offer.offer_id, exc)

        if alerts_deferred > 0 and notifier is not None and alerts_sent > 0:
            try:
                notifier.send_notice(
                    f"Limite de {cap} alertas por ciclo atingido: +{alerts_deferred} oferta(s) elegível(eis) "
                    "ficaram na fila para a próxima execução."
                )
            except Exception as exc:
                logger.warning("Não foi possível enviar aviso de limite de alertas: %s", exc)

        store.prune(max(config.settings.retention_days * 3, 30))
        store.save()

    sources_ok = sum(1 for r in source_results if r.ok)
    sources_failed = sum(1 for r in source_results if not r.ok)
    finished_at = utc_now_iso()

    logger.info(
        "Resumo do ciclo: fontes_ok=%d fontes_erro=%d coletadas=%d elegiveis=%d duplicadas=%d enviadas=%d falhas_envio=%d na_fila=%d",
        sources_ok,
        sources_failed,
        len(unique_offers),
        total_matched,
        duplicates_skipped,
        alerts_sent,
        alerts_failed,
        alerts_deferred,
    )

    return RunSummary(
        started_at=started_at,
        finished_at=finished_at,
        dry_run=dry_run,
        sources_ok=sources_ok,
        sources_failed=sources_failed,
        total_collected=len(unique_offers),
        total_matched=total_matched,
        duplicates_skipped=duplicates_skipped,
        alerts_sent=alerts_sent,
        alerts_failed=alerts_failed,
        alerts_deferred=alerts_deferred,
        source_results=source_results,
        matched_offers=eligible,
    )
