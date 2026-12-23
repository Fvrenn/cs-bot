"""Market.CSGO : export public de tout le catalogue, sans clé.

Le prix est l'annonce la moins chère. Le sens exact de `volume` n'est pas documenté
(sans doute le nombre d'annonces). [à vérifier]
"""

from typing import Any

import httpx

from cs_bot_api.models import Source, TypePrix
from cs_bot_api.sources.base import USER_AGENT, Quote, euros_to_cents

PRICES_URL = "https://market.csgo.com/api/v2/prices/EUR.json"


def parse_prices(payload: Any) -> list[Quote]:
    if payload.get("currency") != "EUR":
        raise ValueError(f"Devise inattendue chez Market.CSGO : {payload.get('currency')}")
    return [
        Quote(
            market_hash_name=item["market_hash_name"],
            type_prix=TypePrix.ANNONCE,
            fenetre=None,
            price_cents=euros_to_cents(item["price"]),
            volume=int(item["volume"]) if item.get("volume") is not None else None,
        )
        for item in payload["items"]
        if item.get("price")
    ]


class MarketCsgo:
    name = Source.MARKET_CSGO

    async def fetch(self, client: httpx.AsyncClient) -> list[Quote]:
        response = await client.get(PRICES_URL, headers={"User-Agent": USER_AGENT}, timeout=60)
        response.raise_for_status()
        return parse_prices(response.json())
