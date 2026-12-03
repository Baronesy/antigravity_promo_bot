"""Notificador oficial via Telegram Bot API."""

from __future__ import annotations

import html
import logging
import time
import requests

from promo_bot.collectors.base import build_http_session
from promo_bot.logging_utils import redact_secrets
from promo_bot.models import MatchedOffer
from promo_bot.notifiers.base import BaseNotifier, NotificationError, format_offer_html

logger = logging.getLogger("promo_bot.notifiers.telegram")


def detect_telegram_chat_id(
    bot_token: str,
    timeout: int = 10,
    session: requests.Session | None = None,
) -> list[dict[str, str]]:
    """Consulta getUpdates para listar chats recentes que enviaram mensagem/start ao bot."""
    token = (bot_token or "").strip()
    if not token:
        raise ValueError("Informe o TELEGRAM_BOT_TOKEN antes de detectar o Chat ID.")

    http = session or build_http_session(retries=1)
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        resp = http.get(url, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        safe_msg = redact_secrets(str(exc), [token])
        raise NotificationError(f"Falha ao consultar getUpdates do Telegram: {safe_msg}") from None

    if not payload.get("ok"):
        raise NotificationError("API do Telegram retornou erro ao consultar getUpdates.")

    found: dict[str, dict[str, str]] = {}
    for update in payload.get("result") or []:
        msg = update.get("message") or update.get("channel_post") or {}
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        if chat_id is None:
            continue
        cid = str(chat_id)
        title = chat.get("title") or " ".join(
            part for part in (chat.get("first_name"), chat.get("last_name")) if part
        )
        username = chat.get("username")
        if title and username:
            label = f"{title} (@{username})"
        elif username:
            label = f"@{username}"
        else:
            label = title or cid
        found[cid] = {
            "chat_id": cid,
            "label": label,
            "type": str(chat.get("type") or "private"),
        }
    return list(found.values())


class TelegramNotifier(BaseNotifier):
    """Envia mensagens HTML via Telegram Bot API com proteção contra vazamento de token."""

    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        timeout: int = 15,
        min_interval_seconds: float = 0.5,
        session: requests.Session | None = None,
    ) -> None:
        self._bot_token = (bot_token or "").strip()
        self._chat_id = (chat_id or "").strip()
        if not self._bot_token or not self._chat_id:
            raise ValueError("TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID são obrigatórios.")
        self._timeout = timeout
        self._min_interval = max(0.0, float(min_interval_seconds))
        self._session = session or build_http_session(retries=1)
        self._last_sent_at: float = 0.0

    def _post_message(self, text_html: str) -> None:
        elapsed = time.monotonic() - self._last_sent_at
        if self._last_sent_at > 0 and elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)

        endpoint = f"https://api.telegram.org/bot{self._bot_token}/sendMessage"
        payload = {
            "chat_id": self._chat_id,
            "text": text_html,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }

        for attempt in range(2):
            try:
                resp = self._session.post(endpoint, json=payload, timeout=self._timeout)
                if resp.status_code == 429 and attempt == 0:
                    retry_after = 1
                    try:
                        retry_after = int(resp.json().get("parameters", {}).get("retry_after", 1))
                    except Exception:
                        retry_after = 1
                    logger.warning("Telegram retornou 429; aguardando %ss...", retry_after)
                    time.sleep(min(max(retry_after, 0), 30))
                    continue

                resp.raise_for_status()
                data = resp.json()
                if not data.get("ok", False):
                    desc = redact_secrets(str(data.get("description") or "erro desconhecido"), [self._bot_token])
                    raise NotificationError(f"Telegram recusou mensagem: {desc}")
                self._last_sent_at = time.monotonic()
                return
            except NotificationError:
                raise
            except Exception as exc:
                safe_msg = redact_secrets(str(exc), [self._bot_token])
                logger.error("Erro ao enviar mensagem para o Telegram: %s", safe_msg)
                raise NotificationError(f"Falha ao enviar para o Telegram: {safe_msg}") from None

    def send_offer(self, matched: MatchedOffer) -> None:
        self._post_message(format_offer_html(matched))

    def send_notice(self, text: str) -> None:
        self._post_message(f"ℹ️ {html.escape(text)}")

    def send_test_message(self) -> None:
        self._post_message(
            "✅ <b>Bot Monitor de Promoções</b>\n"
            "Conexão com o Telegram validada com sucesso! Seus alertas aparecerão aqui."
        )
