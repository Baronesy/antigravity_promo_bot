"""Thread-safe log queue handler and form helper functions for the desktop GUI."""

from __future__ import annotations

import logging
import queue
import re
import unicodedata


def parse_csv_keywords(raw: str) -> list[str]:
    """Splits a comma-separated string into a clean list of keywords."""
    return [part.strip() for part in (raw or "").split(",") if part.strip()]


def slugify_rule_id(name: str) -> str:
    """Builds a safe rule identifier from a human-readable rule name."""
    nfd = unicodedata.normalize("NFD", name or "")
    ascii_only = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_only.lower()).strip("_")
    return slug or "new_rule"


def parse_optional_float_entry(raw: str) -> float | None:
    """Parses an optional numeric entry (supporting dot or comma decimal separators)."""
    cleaned = (raw or "").strip().replace(",", ".")
    if not cleaned:
        return None
    return float(cleaned)


class QueueLogHandler(logging.Handler):
    """Forwards log records into a thread-safe queue polled by the Tkinter main loop."""

    def __init__(self, log_queue: queue.Queue[str]) -> None:
        super().__init__()
        self._queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._queue.put(self.format(record))
        except Exception:
            self.handleError(record)
