from datetime import UTC, datetime, timedelta

from cs_bot_api.valuation import (
    Basis,
    Point,
    drawdown_from_peak,
    is_excluded,
    net_gain,
    net_proceeds,
    peak,
    value_skin,
    variation,
)

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def pt(hours_ago: float, cents: int, volume: int | None = 10) -> Point:
    return Point(observed_at=NOW - timedelta(hours=hours_ago), price_cents=cents, volume=volume)


def test_value_is_latest_cours() -> None:
    valuation = value_skin(cours=pt(1, 2259), annonce=pt(1, 2090), now=NOW)

    assert valuation is not None
    assert valuation.price_cents == 2259
    assert valuation.basis is Basis.COURS
    assert valuation.stale is False


def test_old_cours_is_kept_but_marked_stale() -> None:
    valuation = value_skin(cours=pt(24 * 10, 1500), annonce=pt(1, 1400), now=NOW)

    assert valuation is not None
    assert valuation.price_cents == 1500
    assert valuation.stale is True
    assert valuation.as_of == NOW - timedelta(days=10)


def test_value_falls_back_to_annonce_without_any_cours() -> None:
    valuation = value_skin(cours=None, annonce=pt(1, 98229), now=NOW)

    assert valuation is not None
    assert valuation.price_cents == 98229
    assert valuation.basis is Basis.ANNONCE


def test_no_price_at_all_gives_no_value() -> None:
    assert value_skin(cours=None, annonce=None, now=NOW) is None


def test_exclusion_under_threshold_or_without_value() -> None:
    assert is_excluded(None, threshold_cents=50)
    assert is_excluded(value_skin(cours=pt(1, 49), annonce=None, now=NOW), threshold_cents=50)
    assert not is_excluded(value_skin(cours=pt(1, 50), annonce=None, now=NOW), threshold_cents=50)


def test_net_proceeds_deduct_sell_fee() -> None:
    assert net_proceeds(10000, fee_bps=200) == 9800
    assert net_proceeds(2259, fee_bps=200) == 2214  # 2213,82 arrondi


def test_net_gain_is_net_proceeds_minus_purchase() -> None:
    assert net_gain(10000, purchase_cents=8000, fee_bps=200) == 1800
    assert net_gain(10000, purchase_cents=9900, fee_bps=200) == -100


def test_variation_compares_latest_with_point_before_cutoff() -> None:
    points = [pt(24 * 8, 1000), pt(24 * 7 + 1, 1100), pt(24 * 3, 1500), pt(1, 1210)]

    assert variation(points, now=NOW, days=7) == 10.0


def test_variation_needs_enough_history() -> None:
    points = [pt(24 * 3, 1000), pt(1, 1200)]

    assert variation(points, now=NOW, days=7) is None


def test_peak_and_drawdown() -> None:
    points = [pt(50, 1000), pt(40, 2000), pt(30, 2000), pt(1, 1500)]

    top = peak(points)
    assert top is not None
    assert top.price_cents == 2000
    assert top.observed_at == NOW - timedelta(hours=40)
    assert drawdown_from_peak(points) == -25.0


def test_empty_series_have_no_stats() -> None:
    assert peak([]) is None
    assert drawdown_from_peak([]) is None
    assert variation([], now=NOW, days=7) is None
