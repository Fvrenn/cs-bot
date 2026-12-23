"""Skinport : annonces (/v1/items) et ventes agrégées (/v1/sales/history), sans clé.

Limite documentée : 8 requêtes / 5 min pour ces deux endpoints, réponses en cache 5 min.
Les phases de Doppler arrivent en entrées séparées (champ `version`). L'inventaire Steam
ne permet pas de les distinguer, donc on les fusionne par nom.
"""

from collections import defaultdict
from decimal import Decimal
from typing import Any

import httpx

from cs_bot_api.models import FenetreVentes, Source, TypePrix
from cs_bot_api.sources.base import USER_AGENT, Quote, euros_to_cents

BASE_URL = "https://api.skinport.com/v1"
PARAMS = {"app_id": "730", "currency": "EUR"}
WINDOWS = {
    "last_24_hours": FenetreVentes.H24,
    "last_7_days": FenetreVentes.J7,
    "last_30_days": FenetreVentes.J30,
}


def _group_by_name(entries: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in entries:
        if entry.get("currency", "EUR") != "EUR":
            raise ValueError(f"Devise inattendue chez Skinport : {entry.get('currency')}")
        groups[entry["market_hash_name"]].append(entry)
    return groups


def parse_items(payload: Any) -> list[Quote]:
    quotes = []
    for name, versions in _group_by_name(payload).items():
        prices = [v["min_price"] for v in versions if v.get("min_price") is not None]
        if not prices:
            continue
        quotes.append(
            Quote(
                market_hash_name=name,
                type_prix=TypePrix.ANNONCE,
                fenetre=None,
                price_cents=min(euros_to_cents(p) for p in prices),
                volume=sum(v.get("quantity") or 0 for v in versions),
            )
        )
    return quotes


def parse_sales_history(payload: Any) -> list[Quote]:
    quotes = []
    for name, versions in _group_by_name(payload).items():
        for key, fenetre in WINDOWS.items():
            stats = [
                v[key] for v in versions if v[key]["volume"] > 0 and v[key]["median"] is not None
            ]
            volume = sum(s["volume"] for s in stats)
            if volume == 0:
                continue
            # Une seule entrée : sa médiane. Plusieurs phases : moyenne des médianes
            # pondérée par le nombre de ventes de chaque phase.
            weighted = sum(Decimal(str(s["median"])) * s["volume"] for s in stats) / volume
            quotes.append(
                Quote(
                    market_hash_name=name,
                    type_prix=TypePrix.VENTE,
                    fenetre=fenetre,
                    price_cents=euros_to_cents(str(weighted)),
                    volume=volume,
                )
            )
    return quotes


class Skinport:
    name = Source.SKINPORT

    async def _get(self, client: httpx.AsyncClient, path: str) -> Any:
        response = await client.get(
            f"{BASE_URL}{path}",
            params=PARAMS,
            headers={"Accept-Encoding": "br", "User-Agent": USER_AGENT},
            timeout=60,
        )
        response.raise_for_status()
        return response.json()

    async def fetch(self, client: httpx.AsyncClient) -> list[Quote]:
        items = await self._get(client, "/items")
        sales = await self._get(client, "/sales/history")
        return parse_items(items) + parse_sales_history(sales)
