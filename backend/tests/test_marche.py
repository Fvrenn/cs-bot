from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.collector import register_catalogue
from cs_bot_api.historique import import_csfloat
from cs_bot_api.marche import record_market_day, upsert_prix_jours
from cs_bot_api.models import (
    FenetreVentes,
    HistoriqueImport,
    PrixJour,
    SerieJour,
    Skin,
    Suivi,
    TypePrix,
)
from cs_bot_api.sources.base import Quote
from cs_bot_api.sources.change import Taux
from cs_bot_api.sources.csfloat import GRAPH_URL, parse_graph
from tests.conftest import register, user_by_email

NAMES = ["A | Hausse", "B | Baisse", "C | Stable", "D | Pas cher", "E | Peu vendu", "F | Nouveau"]


async def catalogue(session: AsyncSession) -> dict[str, int]:
    await register_catalogue(session, set(NAMES))
    await session.commit()
    return {s.market_hash_name: s.id for s in await session.scalars(select(Skin))}


async def days(session: AsyncSession, rows: list[tuple[int, date, int, int]]) -> None:
    await upsert_prix_jours(
        session,
        [
            {"skin_id": s, "serie": SerieJour.COURS, "day": d, "price_cents": p, "volume": v}
            for s, d, p, v in rows
        ],
    )
    await session.commit()


async def test_market_day_keeps_last_value_of_the_day(session: AsyncSession) -> None:
    ids = await catalogue(session)
    now = datetime(2026, 12, 25, 10, tzinfo=UTC)

    def quotes(cents: int) -> list[Quote]:
        return [
            Quote("A | Hausse", TypePrix.VENTE, FenetreVentes.J7, cents, 40),
            Quote("A | Hausse", TypePrix.VENTE, FenetreVentes.H24, 1, 2),
            Quote("A | Hausse", TypePrix.ANNONCE, None, 2, 9),
            Quote("Inconnu", TypePrix.VENTE, FenetreVentes.J7, 3, 9),
        ]

    assert await record_market_day(session, quotes(1000), now) == 1
    await record_market_day(session, quotes(1200), now + timedelta(hours=1))
    await session.commit()
    rows = (await session.scalars(select(PrixJour))).all()
    assert [(r.skin_id, r.day, r.price_cents, r.volume) for r in rows] == [
        (ids["A | Hausse"], date(2026, 12, 25), 1200, 40)
    ]


async def test_market_movers_filter_noise_and_flag_mine(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await register(client)
    ids = await catalogue(session)
    user = await user_by_email(session, "moi@example.com")
    session.add(Suivi(user_id=user.id, skin_id=ids["B | Baisse"]))
    await session.commit()

    empty = (await client.get("/marche", params={"periode": "7d"})).json()
    assert empty["hausses"] == [] and empty["historique_depuis"] is None

    today = date(2026, 12, 25)
    week_ago = today - timedelta(days=7)
    await days(
        session,
        [
            (ids["A | Hausse"], week_ago, 1000, 50),
            (ids["A | Hausse"], today, 1300, 50),
            (ids["B | Baisse"], week_ago, 2000, 50),
            (ids["B | Baisse"], today, 1500, 50),
            (ids["C | Stable"], week_ago, 500, 50),
            (ids["C | Stable"], today, 500, 50),
            (ids["D | Pas cher"], week_ago, 50, 500),
            (ids["D | Pas cher"], today, 99, 500),
            (ids["E | Peu vendu"], week_ago, 1000, 3),
            (ids["E | Peu vendu"], today, 5000, 3),
            (ids["F | Nouveau"], today, 1000, 50),
        ],
    )

    data = (await client.get("/marche", params={"periode": "7d"})).json()
    assert (data["jour"], data["jour_reference"]) == ("2026-12-25", "2026-12-18")
    assert [(m["name"], m["variation"]) for m in data["hausses"]] == [("A | Hausse", 30.0)]
    assert [(m["name"], m["variation"], m["suivi"]) for m in data["baisses"]] == [
        ("B | Baisse", -25.0, True)
    ]
    assert (data["en_hausse"], data["en_baisse"], data["total"]) == (1, 1, 3)
    assert data["variation_mediane"] == 0.0

    # Pas encore 30 jours d'historique.
    month = (await client.get("/marche", params={"periode": "30d"})).json()
    assert month["hausses"] == [] and month["historique_depuis"] == "2026-12-18"


def test_csfloat_graph_and_rates() -> None:
    days = parse_graph(
        [
            {"count": 3, "day": "2026-12-21T00:00:00Z", "avg_price": 1234.5},
            {"count": 0, "day": "2026-12-20T00:00:00Z", "avg_price": 0},
            {"count": 2, "day": "2026-12-19T00:00:00Z", "avg_price": 1000},
        ]
    )
    assert [(d.day, d.ventes) for d in days] == [(date(2026, 12, 19), 2), (date(2026, 12, 21), 3)]
    taux = Taux({date(2026, 12, 18): Decimal("0.9"), date(2026, 12, 21): Decimal("0.8")})
    assert taux.on(date(2026, 12, 17)) is None
    assert taux.on(date(2026, 12, 20)) == Decimal("0.9")  # dimanche : taux du vendredi
    assert taux.to_eur_cents(Decimal("1234.5"), date(2026, 12, 21)) == 988


def graph_url(name: str) -> str:
    return GRAPH_URL.format(name=name.replace(" ", "%20").replace("|", "%7C"))


async def test_csfloat_import_converts_and_refreshes(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await register(client)
    ids = await catalogue(session)
    for name in ("A | Hausse", "B | Baisse"):
        await client.put(f"/suivis/{ids[name]}")
    rates = {
        "base": "USD",
        "rates": {"2026-12-18": {"EUR": 0.9}, "2026-12-21": {"EUR": 0.8}},
    }
    graph = [
        {"count": 4, "day": "2026-12-21T00:00:00Z", "avg_price": 2000},
        {"count": 2, "day": "2026-12-20T00:00:00Z", "avg_price": 1000},
    ]
    now = datetime(2026, 12, 21, 12, tzinfo=UTC)

    with respx.mock as mock:
        mock.get(host="api.frankfurter.dev").mock(return_value=httpx.Response(200, json=rates))
        a = mock.get(graph_url("A | Hausse")).mock(return_value=httpx.Response(200, json=graph))
        b = mock.get(graph_url("B | Baisse")).mock(return_value=httpx.Response(500))
        async with httpx.AsyncClient() as http:
            assert await import_csfloat(session, http, now, pause_seconds=0) == 1
            assert (a.call_count, b.call_count) == (1, 1)
            # Moins de 20 h plus tard : A n'est pas réimporté, B (en échec) l'est.
            await import_csfloat(session, http, now + timedelta(hours=1), pause_seconds=0)
            assert (a.call_count, b.call_count) == (1, 2)
            await import_csfloat(session, http, now + timedelta(hours=21), pause_seconds=0)
            assert a.call_count == 2

    rows = (
        await session.scalars(select(PrixJour).where(PrixJour.serie == SerieJour.CSFLOAT))
    ).all()
    assert sorted((r.day, r.price_cents, r.volume) for r in rows) == [
        (date(2026, 12, 20), 900, 2),  # dimanche : taux du vendredi
        (date(2026, 12, 21), 1600, 4),
    ]
    imports = {i.skin_id: i.ok for i in await session.scalars(select(HistoriqueImport))}
    assert imports == {ids["A | Hausse"]: True, ids["B | Baisse"]: False}

    detail = (await client.get(f"/skins/{ids['A | Hausse']}")).json()
    # Médiane glissante sur 7 jours.
    assert [p["v"] for p in detail["historique"]["csfloat"]] == [900, 1250]
    assert detail["historique"]["csfloat_depuis"] == "2026-12-20"


async def test_csfloat_rate_limit_stops_the_run(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await register(client)
    ids = await catalogue(session)
    for name in ("A | Hausse", "B | Baisse"):
        await client.put(f"/suivis/{ids[name]}")
    with respx.mock as mock:
        mock.get(host="api.frankfurter.dev").mock(
            return_value=httpx.Response(200, json={"base": "USD", "rates": {}})
        )
        limited = mock.get(host="csfloat.com").mock(return_value=httpx.Response(429))
        async with httpx.AsyncClient() as http:
            assert await import_csfloat(session, http, datetime.now(UTC), pause_seconds=0) == 0
        assert limited.call_count == 1
    assert (await session.scalars(select(HistoriqueImport))).all() == []
