"""Funções auxiliares e handler de log thread-safe para a interface gráfica."""

from __future__ import annotations

import logging
import queue
import re
import unicodedata


def parse_csv_keywords(raw: str) -> list[str]:
    """Converte texto separado por vírgula em lista limpa de palavras-chave."""
    return [part.strip() for part in (raw or "").split(",") if part.strip()]


def slugify_rule_id(name: str) -> str:
    """Gera identificador seguro a partir do nome da regra."""
    nfd = unicodedata.normalize("NFD", name or "")
    ascii_only = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_only.lower()).strip("_")
    return slug or "nova_regra"


def parse_optional_float_entry(raw: str) -> float | None:
    """Converte entrada numérica opcional (aceita vírgula ou ponto decimal)."""
    cleaned = (raw or "").strip().replace(",", ".")
    if not cleaned:
        return None
    return float(cleaned)


class QueueLogHandler(logging.Handler):
    """Encaminha mensagens de log para uma fila thread-safe lida pela GUI."""

    def __init__(self, log_queue: queue.Queue[str]) -> None:
        super().__init__()
        self._queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._queue.put(self.format(record))
        except Exception:
            self.handleError(record)
