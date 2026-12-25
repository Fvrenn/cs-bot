from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.inventory import sync_inventory
from cs_bot_api.models import Exemplaire, Skin
from cs_bot_api.prices import ANNONCES_MARKET_CSGO, COURS
from cs_bot_api.steam import InventoryItem
from tests.conftest import add_releve, register, user_by_email

REDLINE = "AK-47 | Redline (Field-Tested)"
SLATE = "AK-47 | Slate (Field-Tested)"


async def setup_owner(client: httpx.AsyncClient, session: AsyncSession) -> dict[str, int]:
    await register(client)
    user = await user_by_email(session, "moi@example.com")
    items = [
        InventoryItem(asset_id="1", market_hash_name=REDLINE, icon_url=""),
        InventoryItem(asset_id="2", market_hash_name=SLATE, icon_url=""),
    ]
    await sync_inventory(session, user, items, datetime.now(UTC))
    skins = {s.market_hash_name: s.id for s in await session.scalars(select(Skin))}
    return skins


async def test_skin_page_curves_stats_and_gap(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    skins = await setup_owner(client, session)
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    redline = skins[REDLINE]
    # 9 jours de cours horaires à 2000, trou de 5 h il y a 2 jours, puis remontée à 2200.
    for hours_ago in range(24 * 9, 0, -1):
        if 48 <= hours_ago < 53:
            continue
        cents = 2200 if hours_ago <= 24 else 2000
        await add_releve(session, redline, COURS, cents, now - timedelta(hours=hours_ago))
    await add_releve(session, redline, ANNONCES_MARKET_CSGO, 2317, now - timedelta(hours=1))

    detail = (await client.get(f"/skins/{redline}?period=7d")).json()

    assert detail["unit_value_cents"] == 2200
    assert detail["basis"] == "cours"
    assert detail["stats"]["variation_7d"] == 10.0
    assert detail["stats"]["variation_30d"] is None  # moins de 30 jours de suivi
    assert detail["stats"]["peak_cents"] == 2200
    assert detail["stats"]["drawdown_pct"] == 0.0
    values = [p["v"] for p in detail["curves"]["cours"]]
    assert values.count(None) == 1  # le trou de collecte
    # Points de 167 h à 1 h (celui de 168 h tombe juste hors fenêtre),
    # moins le trou, plus la coupure.
    assert len(values) == 167 - 5 + 1
    assert [p["v"] for p in detail["curves"]["annonces_market_csgo"]] == [2317]
    assert detail["curves"]["annonces_skinport"] == []


async def test_period_changes_curves_not_stats(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    skins = await setup_owner(client, session)
    now = datetime.now(UTC)
    for days_ago, cents in ((40, 1000), (20, 1500), (0, 1200)):
        await add_releve(session, skins[SLATE], COURS, cents, now - timedelta(days=days_ago))

    short = (await client.get(f"/skins/{skins[SLATE]}?period=7d")).json()
    full = (await client.get(f"/skins/{skins[SLATE]}?period=all")).json()

    assert len([p for p in short["curves"]["cours"] if p["v"]]) == 1
    assert len([p for p in full["curves"]["cours"] if p["v"]]) == 3
    assert short["stats"] == full["stats"]
    assert full["stats"]["peak_cents"] == 1500
    assert full["stats"]["drawdown_pct"] == -20.0


async def test_estimate_links_purchase_to_first_real_point(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    skins = await setup_owner(client, session)
    first = datetime.now(UTC) - timedelta(days=2)
    await add_releve(session, skins[REDLINE], COURS, 2259, first)
    exemplaire = await session.scalar(
        select(Exemplaire).where(Exemplaire.skin_id == skins[REDLINE])
    )
    assert exemplaire is not None
    await client.patch(
        f"/exemplaires/{exemplaire.id}",
        json={"purchase_price_cents": 1500, "purchase_date": "2026-01-15"},
    )

    detail = (await client.get(f"/skins/{skins[REDLINE]}")).json()

    estimate = detail["estimates"][0]["points"]
    assert estimate[0] == {"t": "2026-01-15T00:00:00Z", "v": 1500}
    assert estimate[1]["v"] == 2259
    assert detail["exemplaires"][0]["net_gain_cents"] == 2214 - 1500
    # Le tracé estimé n'entre pas dans les chiffres.
    assert detail["stats"]["peak_cents"] == 2259


async def test_no_estimate_when_bought_after_tracking_started(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    skins = await setup_owner(client, session)
    await add_releve(session, skins[REDLINE], COURS, 2259, datetime.now(UTC) - timedelta(days=2))
    exemplaire = await session.scalar(
        select(Exemplaire).where(Exemplaire.skin_id == skins[REDLINE])
    )
    assert exemplaire is not None
    await client.patch(
        f"/exemplaires/{exemplaire.id}",
        json={"purchase_price_cents": 1500, "purchase_date": date.today().isoformat()},
    )

    assert (await client.get(f"/skins/{skins[REDLINE]}")).json()["estimates"] == []


async def test_dashboard_movers(client: httpx.AsyncClient, session: AsyncSession) -> None:
    skins = await setup_owner(client, session)
    now = datetime.now(UTC)
    for skin, old, new in ((REDLINE, 2000, 2400), (SLATE, 400, 300)):
        await add_releve(session, skins[skin], COURS, old, now - timedelta(days=8))
        await add_releve(session, skins[skin], COURS, new, now - timedelta(hours=1))

    assert (await client.get("/dashboard")).json()["total_value_cents"] == 2700
    data = (await client.get("/dashboard/variations", params={"periode": "7d"})).json()
    assert [(m["name"], m["variation"]) for m in data["hausses"]] == [(REDLINE, 20.0)]
    assert [(m["name"], m["variation"]) for m in data["baisses"]] == [(SLATE, -25.0)]
