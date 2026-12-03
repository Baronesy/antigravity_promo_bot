"""Interface base e helpers HTTP compartilhados para coletores."""

from __future__ import annotations

from abc import ABC, abstractmethod
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from promo_bot.models import Offer, SourceConfig

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def build_http_session(retries: int = 2) -> requests.Session:
    """Cria requests.Session com cabeçalhos de navegador e retry apenas para erros transitórios."""
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept": "application/json, text/html, application/xhtml+xml, application/xml;q=0.9, */*;q=0.8",
        }
    )
    retry = Retry(
        total=retries,
        connect=retries,
        read=retries,
        status=retries,
        backoff_factor=0.6,
        status_forcelist=(500, 502, 503, 504),
        allowed_methods=("GET", "HEAD"),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def decode_utf8_response(response: requests.Response) -> str:
    """Decodifica conteúdo HTTP em UTF-8 evitando erro de charset ausente (ex.: Pelando)."""
    raw = getattr(response, "content", None)
    if isinstance(raw, (bytes, bytearray)):
        return raw.decode("utf-8", errors="replace")
    return str(getattr(response, "text", ""))


class BaseCollector(ABC):
    """Contrato base para todos os coletores de ofertas."""

    def __init__(self, session: requests.Session | None = None) -> None:
        self._session = session

    def get_session(self) -> requests.Session:
        if self._session is None:
            self._session = build_http_session()
        return self._session

    @abstractmethod
    def collect(self, source: SourceConfig, timeout: int = 15) -> list[Offer]:
        """Coleta ofertas da fonte configurada e retorna lista normalizada."""
