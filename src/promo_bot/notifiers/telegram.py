"""Official Telegram Bot API notifier."""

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
    """Queries Telegram getUpdates to list recent chats that messaged the bot."""
    token = (bot_token or "").strip()
    if not token:
        raise ValueError("Enter TELEGRAM_BOT_TOKEN before detecting Chat ID.")

    http = session or build_http_session(retries=1)
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        resp = http.get(url, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        safe_msg = redact_secrets(str(exc), [token])
        raise NotificationError(f"Failed to query Telegram getUpdates: {safe_msg}") from None

    if not payload.get("ok"):
        raise NotificationError("Telegram API returned an error when querying getUpdates.")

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
    """Sends HTML-formatted messages through Telegram Bot API with token redaction."""

    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        timeout: int = 15,
        min_interval_seconds: float = 0.5,
        retry_max_wait_seconds: int = 30,
        disable_web_page_preview: bool = False,
        session: requests.Session | None = None,
    ) -> None:
        self._bot_token = (bot_token or "").strip()
        self._chat_id = (chat_id or "").strip()
        if not self._bot_token or not self._chat_id:
            raise ValueError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required.")
        self._timeout = timeout
        self._min_interval = max(0.0, float(min_interval_seconds))
        self._retry_max_wait = max(0, int(retry_max_wait_seconds))
        self._disable_preview = bool(disable_web_page_preview)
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
            "disable_web_page_preview": self._disable_preview,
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
                    logger.warning("Telegram returned HTTP 429; waiting %ss...", retry_after)
                    time.sleep(min(max(retry_after, 0), self._retry_max_wait))
                    continue

                resp.raise_for_status()
                data = resp.json()
                if not data.get("ok", False):
                    desc = redact_secrets(str(data.get("description") or "unknown error"), [self._bot_token])
                    raise NotificationError(f"Telegram rejected message: {desc}")
                self._last_sent_at = time.monotonic()
                return
            except NotificationError:
                raise
            except Exception as exc:
                safe_msg = redact_secrets(str(exc), [self._bot_token])
                logger.error("Failed to send Telegram message: %s", safe_msg)
                raise NotificationError(f"Failed to send Telegram alert: {safe_msg}") from None

    def send_offer(self, matched: MatchedOffer) -> None:
        self._post_message(format_offer_html(matched))

    def send_notice(self, text: str) -> None:
        self._post_message(f"ℹ️ {html.escape(text)}")

    def send_test_message(self) -> None:
        self._post_message(
            "✅ <b>Promo Monitor Bot</b>\n"
            "Telegram connection verified! Your deal alerts will appear here."
        )
