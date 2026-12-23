from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

import httpx

from cs_bot_api.models import FenetreVentes, Source, TypePrix

USER_AGENT = "cs-bot-tracker/0.1 (suivi personnel de prix)"


@dataclass(frozen=True)
class Quote:
    """Un prix renvoyé par une source, avant d'être enregistré comme relevé."""

    market_hash_name: str
    type_prix: TypePrix
    fenetre: FenetreVentes | None
    price_cents: int
    volume: int | None


class PriceSource(Protocol):
    name: Source

    async def fetch(self, client: httpx.AsyncClient) -> list[Quote]:
        """Renvoie tout le catalogue de la source en euros, en un minimum d'appels."""
        ...


def euros_to_cents(amount: float | str) -> int:
    return int((Decimal(str(amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
