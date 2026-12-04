"""Base interface and shared HTTP helpers for deal collectors."""

from __future__ import annotations

from abc import ABC, abstractmethod
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from promo_bot.models import Offer, SourceConfig
from promo_bot.parameters_manager import BotParameters

DEFAULT_USER_AGENT = BotParameters.default_user_agent
DEFAULT_ACCEPT_LANGUAGE = BotParameters.default_accept_language


def build_http_session(
    retries: int = 2,
    backoff_factor: float = 0.6,
    user_agent: str = DEFAULT_USER_AGENT,
    accept_language: str = DEFAULT_ACCEPT_LANGUAGE,
) -> requests.Session:
    """Creates a requests.Session with realistic browser headers and transient-only retries."""
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": user_agent,
            "Accept-Language": accept_language,
            "Accept": "application/json, text/html, application/xhtml+xml, application/xml;q=0.9, */*;q=0.8",
        }
    )
    retry = Retry(
        total=max(0, int(retries)),
        connect=max(0, int(retries)),
        read=max(0, int(retries)),
        status=max(0, int(retries)),
        backoff_factor=max(0.0, float(backoff_factor)),
        status_forcelist=(500, 502, 503, 504),
        allowed_methods=("GET", "HEAD"),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def decode_utf8_response(response: requests.Response) -> str:
    """Decodes HTTP payload explicitly as UTF-8 to avoid missing-charset mojibake."""
    raw = getattr(response, "content", None)
    if isinstance(raw, (bytes, bytearray)):
        return raw.decode("utf-8", errors="replace")
    return str(getattr(response, "text", ""))


class BaseCollector(ABC):
    """Abstract base contract for all deal collectors."""

    def __init__(
        self,
        session: requests.Session | None = None,
        parameters: BotParameters | None = None,
    ) -> None:
        self._session = session
        self._parameters = parameters or BotParameters()

    def get_session(self) -> requests.Session:
        if self._session is None:
            self._session = build_http_session(
                retries=self._parameters.http_max_retries,
                backoff_factor=self._parameters.http_retry_backoff_factor,
                user_agent=self._parameters.default_user_agent,
                accept_language=self._parameters.default_accept_language,
            )
        return self._session

    @abstractmethod
    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        """Collects deals from the configured source and returns normalized Offer objects."""
