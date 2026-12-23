import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import respx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.collector import collect, has_new_tracked_skins, tracked_skins
from cs_bot_api.config import get_settings
from cs_bot_api.inventory import sync_inventory
from cs_bot_api.models import PortfolioSnapshot, Releve, Skin, Suivi, User
from cs_bot_api.portfolio import snapshot_portfolio
from cs_bot_api.sources.market_csgo import MarketCsgo
from cs_bot_api.sources.skinport import Skinport
from cs_bot_api.steam import InventoryItem
from tests.conftest import register

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 23, 12, 7, tzinfo=UTC)
REDLINE = "AK-47 | Redline (Field-Tested)"


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


async def owner(session: AsyncSession, names: list[str], email: str = "a@example.com") -> User:
    user = User(email=email, password_hash="x")
    session.add(user)
    await session.commit()
    items = [
        InventoryItem(asset_id=str(i), market_hash_name=n, icon_url="") for i, n in enumerate(names)
    ]
    await sync_inventory(session, user, items, NOW)
    return user


def mock_sources(mock: respx.MockRouter, market_status: int = 200) -> None:
    mock.get("https://api.skinport.com/v1/items").mock(
        return_value=httpx.Response(200, json=fixture("skinport_items.json"))
    )
    mock.get("https://api.skinport.com/v1/sales/history").mock(
        return_value=httpx.Response(200, json=fixture("skinport_sales_history.json"))
    )
    mock.get("https://market.csgo.com/api/v2/prices/EUR.json").mock(
        return_value=httpx.Response(market_status, json=fixture("market_csgo_prices_eur.json"))
    )


async def test_only_owned_skins_are_recorded(session: AsyncSession) -> None:
    await owner(session, [REDLINE])
    with respx.mock as mock:
        mock_sources(mock)
        async with httpx.AsyncClient() as client:
            run = await collect(session, Skinport(), client, NOW)

    assert run.ok
    releves = (await session.scalars(select(Releve))).all()
    # Redline FT : une annonce et une vente par fenêtre (24 h, 7 j, 30 j). Rien d'autre.
    assert run.points == 4
    assert {(r.type_prix, r.fenetre) for r in releves} == {
        ("annonce", None),
        ("vente", "24h"),
        ("vente", "7d"),
        ("vente", "30d"),
    }
    assert all(r.observed_at == NOW and r.currency == "EUR" for r in releves)


async def test_skinport_names_fill_the_catalogue(session: AsyncSession) -> None:
    with respx.mock as mock:
        mock_sources(mock)
        async with httpx.AsyncClient() as client:
            await collect(session, Skinport(), client, NOW)
            await collect(session, MarketCsgo(), client, NOW)

    names = set(await session.scalars(select(Skin.market_hash_name)))
    skinport_names = {e["market_hash_name"] for e in fixture("skinport_items.json")}
    assert names == skinport_names  # Market.CSGO n'ajoute rien au catalogue
    assert await tracked_skins(session) == {}  # le catalogue seul n'est pas relevé


async def test_a_failing_source_does_not_block_the_others(session: AsyncSession) -> None:
    await owner(session, [REDLINE])
    with respx.mock as mock:
        mock_sources(mock, market_status=500)
        async with httpx.AsyncClient() as client:
            market = await collect(session, MarketCsgo(), client, NOW)
            skinport = await collect(session, Skinport(), client, NOW)

    assert not market.ok
    assert market.error is not None and "500" in market.error
    assert skinport.ok and skinport.points == 4


async def test_sold_skins_stop_being_tracked(session: AsyncSession) -> None:
    user = await owner(session, [REDLINE])
    await sync_inventory(session, user, [], NOW)
    with respx.mock as mock:
        mock_sources(mock)
        async with httpx.AsyncClient() as client:
            run = await collect(session, Skinport(), client, NOW)

    assert run.points == 0


async def test_exemplaires_imported_after_the_last_run_need_a_catch_up(
    session: AsyncSession,
) -> None:
    assert not await has_new_tracked_skins(session)
    user = await owner(session, [REDLINE])
    assert await has_new_tracked_skins(session)

    with respx.mock as mock:
        mock_sources(mock)
        async with httpx.AsyncClient() as client:
            await collect(session, Skinport(), client, NOW + timedelta(minutes=1))
    assert not await has_new_tracked_skins(session)

    later = [InventoryItem(asset_id="99", market_hash_name=REDLINE, icon_url="")]
    await sync_inventory(session, user, later, NOW + timedelta(minutes=30))
    assert await has_new_tracked_skins(session)


async def test_a_new_follow_needs_a_catch_up(session: AsyncSession) -> None:
    user = await owner(session, [REDLINE])
    with respx.mock as mock:
        mock_sources(mock)
        async with httpx.AsyncClient() as client:
            await collect(session, Skinport(), client, NOW)
    assert not await has_new_tracked_skins(session)

    slate = await session.scalar(select(Skin.id).where(Skin.market_hash_name != REDLINE).limit(1))
    assert slate is not None
    session.add(Suivi(user_id=user.id, skin_id=slate))  # créé maintenant, après NOW
    await session.commit()
    assert await has_new_tracked_skins(session)


async def test_daily_snapshot_is_overwritten_by_later_runs(session: AsyncSession) -> None:
    user = await owner(session, [REDLINE])
    settings = get_settings()
    with respx.mock as mock:
        mock_sources(mock)
        async with httpx.AsyncClient() as client:
            await collect(session, Skinport(), client, NOW)
    await snapshot_portfolio(session, user.id, NOW, settings)
    await snapshot_portfolio(session, user.id, NOW + timedelta(hours=1), settings)

    snapshots = (await session.scalars(select(PortfolioSnapshot))).all()
    assert len(snapshots) == 1
    assert snapshots[0].value_cents == 2259  # cours = médiane 7 j
    assert await session.scalar(select(func.count()).select_from(Releve)) == 4


async def test_status_page_reports_runs(client: httpx.AsyncClient, session: AsyncSession) -> None:
    await owner(session, [REDLINE])
    with respx.mock(assert_all_called=False) as mock:
        mock.route(host="test").pass_through()
        mock_sources(mock, market_status=429)
        async with httpx.AsyncClient() as http:
            await collect(session, Skinport(), http, datetime.now(UTC))
            await collect(session, MarketCsgo(), http, datetime.now(UTC))
        await register(client)
        status = (await client.get("/status")).json()

    sources = {s["source"]: s for s in status["sources"]}
    assert status["tracked_skins"] == 1
    assert sources["skinport"]["last_run_ok"] is True
    assert sources["skinport"]["points_24h"] == 4
    assert sources["market_csgo"]["last_run_ok"] is False
    assert sources["market_csgo"]["errors_24h"] == 1
    assert sources["market_csgo"]["last_success_at"] is None
