import json
from pathlib import Path

import httpx
import pytest
import respx

from cs_bot_api.models import FenetreVentes, TypePrix
from cs_bot_api.sources.base import Quote, euros_to_cents
from cs_bot_api.sources.market_csgo import MarketCsgo, parse_prices
from cs_bot_api.sources.skinport import Skinport, parse_items, parse_sales_history

FIXTURES = Path(__file__).parent / "fixtures"
KARAMBIT = "★ Karambit | Doppler (Factory New)"


def load(name: str) -> object:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def by_key(quotes: list[Quote]) -> dict[tuple[str, TypePrix, FenetreVentes | None], Quote]:
    return {(q.market_hash_name, q.type_prix, q.fenetre): q for q in quotes}


@pytest.mark.parametrize(
    ("raw", "cents"),
    [(23.24, 2324), ("23.166", 2317), ("3.725", 373), (1500, 150000), ("0.005", 1)],
)
def test_euros_to_cents_rounds_half_up(raw: float | str, cents: int) -> None:
    assert euros_to_cents(raw) == cents


def test_skinport_items_become_annonces() -> None:
    quotes = by_key(parse_items(load("skinport_items.json")))

    redline = quotes[("AK-47 | Redline (Field-Tested)", TypePrix.ANNONCE, None)]
    assert redline.price_cents == 2090
    assert redline.volume == 414


def test_skinport_items_merge_doppler_phases_on_cheapest_listing() -> None:
    quotes = by_key(parse_items(load("skinport_items.json")))

    karambit = quotes[(KARAMBIT, TypePrix.ANNONCE, None)]
    assert karambit.price_cents == 98229
    assert karambit.volume == 53


def test_skinport_sales_give_one_vente_per_window_with_sales() -> None:
    quotes = by_key(parse_sales_history(load("skinport_sales_history.json")))

    redline_ww = "AK-47 | Redline (Well-Worn)"
    assert quotes[(redline_ww, TypePrix.VENTE, FenetreVentes.J7)].price_cents == 1676
    assert quotes[(redline_ww, TypePrix.VENTE, FenetreVentes.J7)].volume == 6
    assert quotes[(redline_ww, TypePrix.VENTE, FenetreVentes.J30)].price_cents == 1712
    # Aucune vente sur 24 h : pas de relevé plutôt qu'un prix nul.
    assert (redline_ww, TypePrix.VENTE, FenetreVentes.H24) not in quotes


def test_skinport_sales_merge_doppler_phases_weighted_by_volume() -> None:
    quotes = by_key(parse_sales_history(load("skinport_sales_history.json")))

    karambit = quotes[(KARAMBIT, TypePrix.VENTE, FenetreVentes.J7)]
    assert karambit.price_cents == 128300
    assert karambit.volume == 25


def test_market_csgo_prices_become_annonces() -> None:
    quotes = by_key(parse_prices(load("market_csgo_prices_eur.json")))

    assert quotes[("AK-47 | Redline (Field-Tested)", TypePrix.ANNONCE, None)].price_cents == 2317
    assert quotes[(KARAMBIT, TypePrix.ANNONCE, None)].price_cents == 108274


def test_market_csgo_rejects_other_currency() -> None:
    with pytest.raises(ValueError):
        parse_prices({"success": True, "currency": "USD", "items": []})


@respx.mock
async def test_skinport_fetch_calls_both_catalogues_with_brotli_header() -> None:
    items = respx.get("https://api.skinport.com/v1/items").mock(
        return_value=httpx.Response(200, json=load("skinport_items.json"))
    )
    sales = respx.get("https://api.skinport.com/v1/sales/history").mock(
        return_value=httpx.Response(200, json=load("skinport_sales_history.json"))
    )

    async with httpx.AsyncClient() as client:
        quotes = await Skinport().fetch(client)

    assert items.calls.last.request.headers["Accept-Encoding"] == "br"
    assert items.calls.last.request.url.params["currency"] == "EUR"
    assert sales.called
    types = {q.type_prix for q in quotes}
    assert types == {TypePrix.ANNONCE, TypePrix.VENTE}


@respx.mock
async def test_market_csgo_fetch_raises_on_http_error() -> None:
    respx.get("https://market.csgo.com/api/v2/prices/EUR.json").mock(
        return_value=httpx.Response(429)
    )

    async with httpx.AsyncClient() as client:
        with pytest.raises(httpx.HTTPStatusError):
            await MarketCsgo().fetch(client)
