"""Taux de change USD→EUR de la BCE, par Frankfurter (sans clé), un taux par jour ouvré."""

from bisect import bisect_right
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import httpx

from cs_bot_api.sources.base import USER_AGENT

RATES_URL = "https://api.frankfurter.dev/v1/{start}.."


class Taux:
    """Taux connus, triés par jour. Un jour sans cotation prend le dernier taux connu."""

    def __init__(self, rates: dict[date, Decimal]) -> None:
        self._days = sorted(rates)
        self._rates = [rates[d] for d in self._days]

    def on(self, day: date) -> Decimal | None:
        index = bisect_right(self._days, day)
        return self._rates[index - 1] if index else None

    def to_eur_cents(self, usd_cents: Decimal, day: date) -> int | None:
        rate = self.on(day)
        if rate is None:
            return None
        return int((usd_cents * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_rates(payload: Any) -> Taux:
    if payload.get("base") != "USD":
        raise ValueError(f"Base inattendue chez Frankfurter : {payload.get('base')}")
    return Taux(
        {date.fromisoformat(day): Decimal(str(r["EUR"])) for day, r in payload["rates"].items()}
    )


async def fetch_usd_eur(client: httpx.AsyncClient, start: date) -> Taux:
    response = await client.get(
        RATES_URL.format(start=start.isoformat()),
        params={"from": "USD", "to": "EUR"},
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    return parse_rates(response.json())
