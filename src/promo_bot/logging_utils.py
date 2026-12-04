"""Logging configuration with automatic secret redaction."""

from __future__ import annotations

import logging
import os
import re
import sys
from typing import Iterable

_TELEGRAM_BOT_PATH_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]{10,}")


def resolve_log_level(level_name: str | int | None) -> int:
    """Converts a log level name (e.g. 'INFO', 'DEBUG') into a logging constant."""
    if isinstance(level_name, int):
        return level_name
    cleaned = str(level_name or "INFO").strip().upper()
    return getattr(logging, cleaned, logging.INFO)


def redact_secrets(text: str, secrets: Iterable[str]) -> str:
    """Replaces known secrets (and bot<token> URL patterns) with [REDACTED]."""
    if not text:
        return text
    result = _TELEGRAM_BOT_PATH_RE.sub("bot[REDACTED]", text)
    for secret in secrets:
        if secret:
            result = result.replace(secret, "[REDACTED]")
    return result


class SecretRedactingFilter(logging.Filter):
    """Logging filter that scrubs tokens from log messages and tracebacks."""

    def __init__(self, extra_secrets: Iterable[str] | None = None) -> None:
        super().__init__()
        self._extra_secrets: set[str] = {s for s in (extra_secrets or []) if s}

    def add_secret(self, secret: str | None) -> None:
        if secret:
            self._extra_secrets.add(secret)

    def _active_secrets(self) -> list[str]:
        secrets = set(self._extra_secrets)
        for env_key in ("TELEGRAM_BOT_TOKEN",):
            val = os.environ.get(env_key, "").strip()
            if val:
                secrets.add(val)
        return sorted(secrets, key=len, reverse=True)

    def filter(self, record: logging.LogRecord) -> bool:
        secrets = self._active_secrets()
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg, secrets)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v, secrets) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(arg, secrets) if isinstance(arg, str) else arg
                    for arg in record.args
                )
        if record.exc_text:
            record.exc_text = redact_secrets(record.exc_text, secrets)
        return True


def ensure_safe_console_streams() -> None:
    """Ensures UTF-8 safe output on Windows consoles with replacement fallback."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                try:
                    stream.reconfigure(errors="replace")
                except Exception:
                    pass


def configure_logging(
    level: int | str = logging.INFO,
    extra_secrets: Iterable[str] | None = None,
    extra_handlers: list[logging.Handler] | None = None,
) -> logging.Logger:
    """Configures the root promo_bot logger with secret redaction enabled."""
    ensure_safe_console_streams()
    resolved_level = resolve_log_level(level)
    redacting_filter = SecretRedactingFilter(extra_secrets)

    logger = logging.getLogger("promo_bot")
    logger.setLevel(resolved_level)
    logger.propagate = False
    logger.handlers.clear()

    formatter = logging.Formatter("[%(asctime)s] %(levelname)-5s %(name)s: %(message)s", "%H:%M:%S")

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(resolved_level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(redacting_filter)
    logger.addHandler(console_handler)

    for handler in extra_handlers or []:
        handler.setFormatter(formatter)
        handler.addFilter(redacting_filter)
        logger.addHandler(handler)

    return logger
