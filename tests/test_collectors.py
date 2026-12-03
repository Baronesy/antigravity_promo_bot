import json
from pathlib import Path
from unittest.mock import MagicMock

from promo_bot.collectors.fixture import FixtureCollector
from promo_bot.collectors.generic_html import GenericHtmlCollector
from promo_bot.collectors.generic_json import GenericJsonCollector
from promo_bot.collectors.kabum import KabumCollector
from promo_bot.collectors.meupc import MeuPcCollector
from promo_bot.collectors.pelando import PelandoCollector
from promo_bot.collectors.promobit import PromobitCollector
from promo_bot.collectors.registry import get_collector
from promo_bot.collectors.rss import RssCollector
from promo_bot.collectors.telegram_channel import TelegramChannelCollector
from promo_bot.models import SourceConfig


def _mock_response(text: str = "", json_data=None, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.content = text.encode("utf-8")
    resp.text = text
    resp.raise_for_status = MagicMock()
    if json_data is not None:
        resp.json = MagicMock(return_value=json_data)
    return resp


def test_kabum_collector_with_and_without_active_offer():
    payload = {
        "data": [
            {
                "id": "912532",
                "attributes": {
                    "title": "Water Cooler MACH1 360mm",
                    "price": 855.54,
                    "price_with_discount": 769.99,
                    "old_price": 0.0,
                    "available": True,
                    "product_link": "water-cooler-mach1",
                    "offer": {
                        "price": 666.66,
                        "price_with_discount": 599.99,
                    },
                },
            },
            {
                "id": "764358",
                "attributes": {
                    "title": "Placa de Vídeo RTX 4060",
                    "price": 2199.00,
                    "price_with_discount": 1899.90,
                    "available": True,
                    "product_link": "placa-rtx-4060",
                    "offer": None,
                },
            },
            {
                "id": "000111",
                "attributes": {
                    "title": "Indisponível",
                    "price": 100.0,
                    "available": False,
                },
            },
        ]
    }
    session = MagicMock()
    session.get.return_value = _mock_response(json_data=payload)

    collector = KabumCollector(session=session)
    offers = collector.collect(
        SourceConfig(name="kabum_hw", type="kabum", params={"mode": "category", "category": "hardware"}),
        timeout=10,
    )
    assert len(offers) == 2
    assert offers[0].offer_id == "kabum:912532"
    assert offers[0].price == 599.99
    assert offers[0].reference_price == 855.54
    assert offers[0].url == "https://www.kabum.com.br/produto/912532/water-cooler-mach1"
    assert offers[1].price == 1899.90
    assert offers[1].reference_price == 2199.00


def test_promobit_collector_handles_old_price_typo_and_expired():
    next_data = {
        "props": {
            "pageProps": {
                "serverOffers": {
                    "offers": [
                        {
                            "offerId": 3292577,
                            "offerTitle": "Monitor LG 22 FHD 120Hz",
                            "offerPrice": 359.91,
                            "offerOldPrice": 630.30,
                            "offerDiscontPercentage": 42.9,
                            "offerSlug": "monitor-lg-22-3292577",
                            "storeName": "Amazon",
                            "offerCoupon": "MONITOR10",
                            "offerStatusName": "APPROVED",
                        },
                        {
                            "offerId": 3217459,
                            "offerTitle": "Shopee PIX DAY",
                            "offerPrice": 53.87,
                            "offerOldPrice": 0.01,
                            "offerDiscontPercentage": 0,
                            "offerSlug": "shopee-pix-day-3217459",
                            "storeName": "Shopee",
                            "offerCoupon": None,
                            "offerStatusName": "TOP_OFFER",
                        },
                        {
                            "offerId": 999,
                            "offerTitle": "Oferta Expirada",
                            "offerPrice": 100.0,
                            "offerSlug": "expirada-999",
                            "offerStatusName": "EXPIRED",
                        },
                    ]
                }
            }
        }
    }
    html = f'<html><body><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></body></html>'
    session = MagicMock()
    session.get.return_value = _mock_response(text=html)

    offers = PromobitCollector(session=session).collect(
        SourceConfig(name="promobit_info", type="promobit", params={"url": "https://www.promobit.com.br/promocoes/informatica/"}),
        timeout=10,
    )
    assert len(offers) == 2
    assert offers[0].offer_id == "promobit:3292577"
    assert offers[0].discount_percent == 42.9
    assert offers[0].coupon == "MONITOR10"
    assert offers[0].url == "https://www.promobit.com.br/oferta/monitor-lg-22-3292577"
    assert offers[1].reference_price is None


def test_pelando_collector_decodes_utf8_and_parses_integer_brl_prices():
    html = """
    <html><body>
      <div class="deal-card">
        <a href="https://www.pelando.com.br/d/placa-rtx-5060-promocao-abc1">Placa de Vídeo RTX 5060 Promoção</a>
        <span>Vendido por</span><span>Amazon</span>
        <span>R$</span><span>2.399</span>
        <a href="https://www.pelando.com.br/d/placa-rtx-5060-promocao-abc1">Ver promoção</a>
      </div>
      <div class="deal-card">
        <a href="https://www.pelando.com.br/d/mouse-gamer-xyz2">Mouse Gamer Sem Fio</a>
        <span>Vendido por</span><span>KaBuM!</span>
        <span>R$</span><span>129,90</span>
      </div>
    </body></html>
    """
    session = MagicMock()
    session.get.return_value = _mock_response(text=html)

    offers = PelandoCollector(session=session).collect(
        SourceConfig(name="pelando_recentes", type="pelando", params={"mode": "recent"}),
        timeout=10,
    )
    assert len(offers) == 2
    assert offers[0].offer_id == "pelando:placa-rtx-5060-promocao-abc1"
    assert "Promoção" in offers[0].title
    assert offers[0].price == 2399.0
    assert offers[0].store == "Amazon"
    assert offers[1].price == 129.90
    assert offers[1].store == "KaBuM!"


def test_rss_generic_json_generic_html_and_fixture_collectors(tmp_path: Path):
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Deals</title>
      <item>
        <title>SSD Kingston NV2 1TB - R$ 379,90</title>
        <link>https://loja.example.com/ssd-1tb?utm_source=rss</link>
        <description>Oferta relâmpago</description>
      </item>
    </channel></rss>"""
    session = MagicMock()
    session.get.return_value = _mock_response(text=rss_xml)
    rss_offers = RssCollector(session=session).collect(
        SourceConfig(name="rss_test", type="rss", params={"url": "https://example.com/rss.xml"}), timeout=10
    )
    assert len(rss_offers) == 1
    assert rss_offers[0].price == 379.90
    assert rss_offers[0].url == "https://loja.example.com/ssd-1tb"

    json_payload = {
        "results": [
            {"id": "j1", "nome": "Air Fryer 4L", "valor": "R$ 289,90", "link": "https://shop.test/af", "loja": "Magalu"}
        ]
    }
    session.get.return_value = _mock_response(json_data=json_payload)
    json_offers = GenericJsonCollector(session=session).collect(
        SourceConfig(
            name="json_test",
            type="json",
            params={
                "url": "https://shop.test/api",
                "items_path": "results",
                "fields": {"id": "id", "title": "nome", "price": "valor", "url": "link", "store": "loja"},
            },
        ),
        timeout=10,
    )
    assert len(json_offers) == 1
    assert json_offers[0].price == 289.90
    assert json_offers[0].store == "Magalu"

    html_doc = """
    <div class="prod"><a class="tit" href="/p/1">Memória DDR5 32GB</a><span class="prc">R$ 649,00</span><span class="loj">Pichau</span></div>
    """
    session.get.return_value = _mock_response(text=html_doc)
    html_offers = GenericHtmlCollector(session=session).collect(
        SourceConfig(
            name="html_test",
            type="html",
            params={
                "url": "https://shop.test/ofertas",
                "item_selector": ".prod",
                "title_selector": ".tit",
                "price_selector": ".prc",
                "link_selector": ".tit",
                "store_selector": ".loj",
                "base_url": "https://shop.test",
            },
        ),
        timeout=10,
    )
    assert len(html_offers) == 1
    assert html_offers[0].url == "https://shop.test/p/1"
    assert html_offers[0].price == 649.0

    fx = tmp_path / "fx.json"
    fx.write_text(json.dumps([{"offer_id": "fx:1", "title": "Teste", "price": 100.0, "url": "https://x.test/1"}]), encoding="utf-8")
    fx_offers = FixtureCollector().collect(
        SourceConfig(name="fx_src", type="fixture", params={"path": str(fx)}), timeout=10
    )
    assert len(fx_offers) == 1
    assert get_collector("kabum").__class__ is KabumCollector


def test_kabum_subcategory_keeps_slash_and_generic_html_reference_price_and_exclude():
    session = MagicMock()
    session.get.return_value = _mock_response(json_data={"data": []})
    KabumCollector(session=session).collect(
        SourceConfig(
            name="kabum_gpu",
            type="kabum",
            params={"mode": "category", "category": "hardware/placa-de-video-vga"},
        ),
        timeout=10,
    )
    called_url = session.get.call_args.args[0]
    assert "products-by-category/hardware/placa-de-video-vga?" in called_url

    html_doc = """
    <article class="product">
      <div class="product-info">
        <a href="/gpu-1"><h3 class="tit">RTX 5070 12GB</h3></a>
        <p class="price-old">R$ 5.200,00</p>
        <p class="price-new">R$ 3.499,00</p>
      </div>
    </article>
    <article class="product">
      <div class="product-info">
        <a href="/gpu-2"><h3 class="tit">RTX 4070 Esgotado</h3></a>
        <span>Produto Esgotado</span>
        <p class="price-new">R$ 3.000,00</p>
      </div>
    </article>
    """
    session.get.return_value = _mock_response(text=html_doc)
    offers = GenericHtmlCollector(session=session).collect(
        SourceConfig(
            name="patoloco_gpu",
            type="html",
            params={
                "url": "https://patoloco.com.br/produtos/placa-de-video",
                "item_selector": "article.product",
                "title_selector": "h3.tit",
                "link_selector": ".product-info > a",
                "price_selector": "p.price-new",
                "reference_price_selector": "p.price-old",
                "store": "Patoloco",
                "exclude_text_contains": ["esgotado"],
            },
        ),
        timeout=10,
    )
    assert len(offers) == 1
    assert offers[0].price == 3499.0
    assert offers[0].reference_price == 5200.0
    assert offers[0].store == "Patoloco"


def test_telegram_channel_and_meupc_collectors():
    tg_html = """
    <html><body>
      <div class="tgme_channel_info_header_title">Placas de vídeo do Guiga</div>
      <div class="tgme_widget_message_wrap">
        <div class="tgme_widget_message" data-post="guigapromos/101">
          <div class="tgme_widget_message_text">
            PATOLOCO | Placa de Vídeo RTX 5060 Ti 8GB<br/>
            💵 R$\xa02.999<br/>
            🎟️ Cupom: GUIGA5<br/>
            <a href="https://patoloco.com.br/rtx-5060-ti?utm_source=tg">https://patoloco.com.br/rtx-5060-ti</a>
          </div>
        </div>
      </div>
      <div class="tgme_widget_message_wrap">
        <div class="tgme_widget_message" data-post="guigapromos/102">
          <div class="tgme_widget_message_text">
            🔥<br/>Voltou!<br/>
            Placa de Vídeo ASRock RX 7600 8GB<br/>
            Resgate todos os cupons desta página: <a href="https://s.shopee.com.br/cupom">cupom</a><br/>
            ✅ Link do produto: <a href="https://s.shopee.com.br/rx7600">produto</a><br/>
            💵 R$ 1.747<br/>
            <a href="?q=%23anuncio">#anuncio</a>
          </div>
        </div>
      </div>
    </body></html>
    """
    session = MagicMock()
    session.get.return_value = _mock_response(text=tg_html)
    tg_offers = TelegramChannelCollector(session=session).collect(
        SourceConfig(name="tg_guiga", type="telegram_channel", params={"channel": "guigapromos"}),
        timeout=10,
    )
    assert len(tg_offers) == 2
    assert tg_offers[0].offer_id == "tg:guigapromos/101"
    assert tg_offers[0].title == "Placa de Vídeo RTX 5060 Ti 8GB"
    assert tg_offers[0].price == 2999.0
    assert tg_offers[0].coupon == "GUIGA5"
    assert tg_offers[0].store == "Patoloco"
    assert tg_offers[0].url == "https://patoloco.com.br/rtx-5060-ti"
    assert tg_offers[1].url == "https://s.shopee.com.br/rx7600"
    assert tg_offers[1].price == 1747.0

    meupc_html = """
    <div class="card">
      <div class="card-content">
        <p class="uppertitle">Amazon</p>
        <h3 class="title"><a href="https://meupc.net/peca/XYZ123/ssd-kingston-1tb">SSD Kingston NV3 1TB</a></h3>
        <span class="tag is-danger">-35%</span>
        <a class="preco" href="https://meupc.net/link/Amazon/XYZ123">R$ 389,90</a>
        <div><strong>Mediana em 90 dias</strong><div>R$ 599,90</div></div>
      </div>
    </div>
    """
    session.get.return_value = _mock_response(text=meupc_html)
    meupc_offers = MeuPcCollector(session=session).collect(
        SourceConfig(name="meupc_ofertas", type="meupc", params={"url": "https://meupc.net/ofertas"}),
        timeout=10,
    )
    assert len(meupc_offers) == 1
    assert meupc_offers[0].offer_id == "meupc:XYZ123"
    assert meupc_offers[0].price == 389.90
    assert meupc_offers[0].reference_price == 599.90
    assert meupc_offers[0].discount_percent == 35.0
    assert meupc_offers[0].store == "Amazon"
    assert get_collector("telegram_channel").__class__ is TelegramChannelCollector
    assert get_collector("meupc").__class__ is MeuPcCollector
