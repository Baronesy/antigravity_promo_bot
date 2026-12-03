"""Configuração de logging com mascaramento automático de segredos."""

from __future__ import annotations

import logging
import os
import re
import sys
from typing import Iterable

_TELEGRAM_BOT_PATH_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]{10,}")


def redact_secrets(text: str, secrets: Iterable[str]) -> str:
    """Substitui qualquer segredo conhecido (ou padrão bot<token>) por [REDACTED]."""
    if not text:
        return text
    result = _TELEGRAM_BOT_PATH_RE.sub("bot[REDACTED]", text)
    for secret in secrets:
        if secret:
            result = result.replace(secret, "[REDACTED]")
    return result


class SecretRedactingFilter(logging.Filter):
    """Filtro de logging que impede vazamento de tokens em mensagens e tracebacks."""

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
    """Garante escrita UTF-8 segura ou fallback com replace em consoles Windows."""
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
    level: int = logging.INFO,
    extra_secrets: Iterable[str] | None = None,
    extra_handlers: list[logging.Handler] | None = None,
) -> logging.Logger:
    """Configura logger raiz da aplicação com proteção contra vazamento de segredos."""
    ensure_safe_console_streams()
    redacting_filter = SecretRedactingFilter(extra_secrets)

    logger = logging.getLogger("promo_bot")
    logger.setLevel(level)
    logger.propagate = False
    logger.handlers.clear()

    formatter = logging.Formatter("[%(asctime)s] %(levelname)-5s %(name)s: %(message)s", "%H:%M:%S")

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(redacting_filter)
    logger.addHandler(console_handler)

    for handler in extra_handlers or []:
        handler.setFormatter(formatter)
        handler.addFilter(redacting_filter)
        logger.addHandler(handler)

    return logger
