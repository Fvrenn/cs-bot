"""Valorisation pure : aucune base, aucun réseau. Toutes les séries sont triées par date."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

# Le worker relève toutes les heures : un cours absent des deux derniers relevés
# veut dire qu'il n'y a plus eu de vente sur la fenêtre du cours.
STALE_AFTER = timedelta(hours=3)


@dataclass(frozen=True)
class Point:
    observed_at: datetime
    price_cents: int
    volume: int | None


class Basis(StrEnum):
    COURS = "cours"
    ANNONCE = "annonce"


@dataclass(frozen=True)
class Valuation:
    price_cents: int
    basis: Basis
    as_of: datetime
    stale: bool


def value_skin(
    cours: Point | None, annonce: Point | None, now: datetime, stale_after: timedelta = STALE_AFTER
) -> Valuation | None:
    """Valeur unitaire d'un skin : dernier cours, sinon dernière annonce de la même source."""
    for point, basis in ((cours, Basis.COURS), (annonce, Basis.ANNONCE)):
        if point is not None:
            return Valuation(
                price_cents=point.price_cents,
                basis=basis,
                as_of=point.observed_at,
                stale=now - point.observed_at > stale_after,
            )
    return None


def is_excluded(valuation: Valuation | None, threshold_cents: int) -> bool:
    return valuation is None or valuation.price_cents < threshold_cents


def _round(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def net_proceeds(value_cents: int, fee_bps: int) -> int:
    """Ce que touche le vendeur une fois les frais de vente retirés."""
    return _round(Decimal(value_cents) * (10000 - fee_bps) / 10000)


def net_gain(value_cents: int, purchase_cents: int, fee_bps: int) -> int:
    return net_proceeds(value_cents, fee_bps) - purchase_cents


def _pct(new: int, old: int) -> float:
    return round((new - old) / old * 100, 1)


def change_since(points: list[Point], now: datetime, days: int) -> tuple[Point, Point] | None:
    """Le dernier point d'il y a `days` jours ou plus, et le dernier point."""
    cutoff = now - timedelta(days=days)
    before = [p for p in points if p.observed_at <= cutoff]
    if not points or not before or before[-1].price_cents == 0:
        return None
    return before[-1], points[-1]


def variation(points: list[Point], now: datetime, days: int) -> float | None:
    """Variation en % entre le dernier point et le dernier point d'il y a `days` jours ou plus."""
    change = change_since(points, now, days)
    return _pct(change[1].price_cents, change[0].price_cents) if change else None


def peak(points: list[Point]) -> Point | None:
    top: Point | None = None
    for point in points:
        if top is None or point.price_cents > top.price_cents:
            top = point
    return top


def drawdown_from_peak(points: list[Point]) -> float | None:
    top = peak(points)
    if top is None or top.price_cents == 0:
        return None
    return _pct(points[-1].price_cents, top.price_cents)
