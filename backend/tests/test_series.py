from datetime import UTC, datetime, timedelta

from cs_bot_api.series import daily_last, rolling_median, with_gaps
from cs_bot_api.valuation import Point

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def pt(hours: float, cents: int) -> Point:
    return Point(observed_at=T0 + timedelta(hours=hours), price_cents=cents, volume=None)


def test_regular_points_have_no_gap() -> None:
    series = with_gaps([pt(0, 100), pt(1, 110), pt(2, 120)], max_gap=timedelta(hours=2))

    assert [v for _, v in series] == [100, 110, 120]


def test_a_hole_in_collection_inserts_a_break() -> None:
    series = with_gaps([pt(0, 100), pt(1, 110), pt(6, 120)], max_gap=timedelta(hours=2))

    assert [v for _, v in series] == [100, 110, None, 120]
    assert series[2][0] == T0 + timedelta(hours=3, minutes=30)


def test_daily_last_keeps_last_point_of_each_utc_day() -> None:
    points = [pt(1, 100), pt(23, 150), pt(25, 200), pt(47, 250)]

    assert [p.price_cents for p in daily_last(points)] == [150, 250]


def test_rolling_median_erases_isolated_spikes_without_looking_ahead() -> None:
    day = datetime(2026, 1, 1, tzinfo=UTC)
    prices = [1000, 1010, 9000, 990, 1000, 1020]
    points = [Point(day + timedelta(days=i), p, 1) for i, p in enumerate(prices)]
    smoothed = [p.price_cents for p in rolling_median(points, timedelta(days=3))]
    # Fenêtre de 3 jours : le jour même et les deux précédents.
    assert smoothed == [1000, 1005, 1010, 1010, 1000, 1000]
