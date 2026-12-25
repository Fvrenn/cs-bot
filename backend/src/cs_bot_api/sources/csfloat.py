"""CSFloat : moyenne des ventes de chaque jour, sans clé (ADR 0004).

Endpoint non documenté : prix en centimes de dollar, du jour le plus récent au plus ancien.
Limite annoncée par les en-têtes : 500 requêtes par fenêtre.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import quote

import httpx

from cs_bot_api.sources.base import USER_AGENT

GRAPH_URL = "https://csfloat.com/api/v1/history/{name}/graph"


class CsfloatRateLimited(Exception):
    pass


@dataclass(frozen=True)
class JourCsfloat:
    day: date
    usd_cents: Decimal
    ventes: int


def parse_graph(payload: Any) -> list[JourCsfloat]:
    days = [
        JourCsfloat(
            day=datetime.fromisoformat(entry["day"]).date(),
            usd_cents=Decimal(str(entry["avg_price"])),
            ventes=int(entry["count"]),
        )
        for entry in payload
        if entry.get("avg_price") and entry.get("count")
    ]
    return sorted(days, key=lambda d: d.day)


async def fetch_graph(client: httpx.AsyncClient, market_hash_name: str) -> list[JourCsfloat]:
    response = await client.get(
        GRAPH_URL.format(name=quote(market_hash_name, safe="")),
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    if response.status_code == 429:
        raise CsfloatRateLimited
    response.raise_for_status()
    return parse_graph(response.json())
