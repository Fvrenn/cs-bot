from datetime import datetime, timedelta
from statistics import median

from cs_bot_api.valuation import Point


def with_gaps(points: list[Point], max_gap: timedelta) -> list[tuple[datetime, int | None]]:
    """Insère une valeur nulle entre deux points trop espacés, pour que la courbe montre le trou."""
    series: list[tuple[datetime, int | None]] = []
    previous: Point | None = None
    for point in points:
        if previous is not None and point.observed_at - previous.observed_at > max_gap:
            middle = previous.observed_at + (point.observed_at - previous.observed_at) / 2
            series.append((middle, None))
        series.append((point.observed_at, point.price_cents))
        previous = point
    return series


def daily_last(points: list[Point]) -> list[Point]:
    """Garde le dernier point de chaque jour UTC, pour les longues périodes."""
    by_day: dict[object, Point] = {}
    for point in points:
        by_day[point.observed_at.date()] = point
    return list(by_day.values())


def rolling_median(points: list[Point], window: timedelta) -> list[Point]:
    """Médiane des points des `window` derniers jours, sans regarder après chaque point.

    Efface les jours isolés tirés par une vente exceptionnelle (stickers, float, phase).
    """
    smoothed: list[Point] = []
    start = 0
    for index, point in enumerate(points):
        while point.observed_at - points[start].observed_at >= window:
            start += 1
        prices = [p.price_cents for p in points[start : index + 1]]
        smoothed.append(
            Point(
                observed_at=point.observed_at,
                price_cents=round(median(prices)),
                volume=point.volume,
            )
        )
    return smoothed
