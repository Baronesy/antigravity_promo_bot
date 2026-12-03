import logging
import pytest

from promo_bot.logging_utils import SecretRedactingFilter, redact_secrets
from promo_bot.models import Offer
from promo_bot.normalize import (
    canonicalize_url,
    finalize_offer,
    make_stable_offer_id,
    normalize_text,
    parse_brl_price,
)


def test_normalize_text_removes_accents_and_extra_spaces():
    assert normalize_text("  Placa de Vídeo   RTX 4060 Ti — Promoção! ") == "placa de video rtx 4060 ti — promocao!"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("R$ 1.799,90", 1799.90),
        ("R$ 5.699", 5699.0),
        ("R$ 21,20", 21.20),
        ("599.99", 599.99),
        (1299.5, 1299.5),
        (2500, 2500.0),
        ("Vendido por Amazon R$ 3.499,00 à vista", 3499.0),
        ("R$ 0,00", None),
        (-10.0, None),
        ("", None),
        (None, None),
    ],
)
def test_parse_brl_price(raw, expected):
    assert parse_brl_price(raw) == expected


def test_canonicalize_url_strips_tracking_params():
    url = "HTTPS://WWW.KaBuM.com.br/produto/123/ssd-nvme?utm_source=x&fbclid=abc&gclid=xyz&keep=1#frag"
    assert canonicalize_url(url) == "https://www.kabum.com.br/produto/123/ssd-nvme?keep=1"


def test_make_stable_offer_id():
    assert make_stable_offer_id("kabum", "912532", "https://kabum.com.br/produto/912532") == "kabum:912532"
    oid1 = make_stable_offer_id("rss", None, "https://example.com/p/1")
    oid2 = make_stable_offer_id("rss", None, "https://example.com/p/1")
    assert oid1.startswith("rss:")
    assert oid1 == oid2


def test_finalize_offer_drops_invalid_reference_price_and_computes_discount():
    offer = Offer(
        offer_id="promobit:1",
        source_name="promobit_geral",
        title="Item",
        price=53.87,
        reference_price=0.01,
        discount_percent=None,
        url="https://www.promobit.com.br/oferta/item?utm_medium=social",
    )
    finalized = finalize_offer(offer)
    assert finalized.reference_price is None
    assert finalized.discount_percent is None
    assert finalized.url == "https://www.promobit.com.br/oferta/item"
    assert finalized.fetched_at

    discounted = finalize_offer(
        Offer(
            offer_id="kabum:1",
            source_name="kabum_hardware",
            title="RTX 4060",
            price=1800.0,
            reference_price=2400.0,
            discount_percent=None,
            url="https://www.kabum.com.br/produto/1",
        )
    )
    assert discounted.discount_percent == 25.0


def test_secret_redacting_filter_masks_token_in_message_and_exception():
    secret = "123456:ABC-DEF_secret_token"
    assert secret not in redact_secrets(f"https://api.telegram.org/bot{secret}/sendMessage", [secret])

    filt = SecretRedactingFilter([secret])
    record = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=10,
        msg="Failed calling https://api.telegram.org/bot%s/sendMessage",
        args=(secret,),
        exc_info=None,
    )
    record.exc_text = f"HTTPError: 401 for url https://api.telegram.org/bot{secret}/sendMessage"
    assert filt.filter(record) is True
    rendered = record.getMessage()
    assert secret not in rendered
    assert secret not in (record.exc_text or "")
    assert "[REDACTED]" in rendered
