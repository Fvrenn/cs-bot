import copy
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.models import Exemplaire, Skin, User
from cs_bot_api.prices import ANNONCES_SKINPORT, COURS
from tests.conftest import add_releve, register, utcnow

STEAM_ID = "76561198000000001"
INVENTORY_URL = f"https://steamcommunity.com/inventory/{STEAM_ID}/730/2"
FIXTURE: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "steam_inventory_730.json").read_text(encoding="utf-8")
)
REDLINE = "AK-47 | Redline (Field-Tested)"
KARAMBIT = "★ Karambit | Doppler (Factory New)"


@pytest.fixture
def steam() -> Any:
    with respx.mock(assert_all_called=False) as mock:
        mock.route(host="test").pass_through()
        yield mock


async def link_steam(client: httpx.AsyncClient, steam: Any, inventory: dict[str, Any]) -> None:
    steam.get(INVENTORY_URL).mock(return_value=httpx.Response(200, json=inventory))
    response = await client.put("/me/steam", json={"steam": STEAM_ID})
    assert response.status_code == 200, response.text


async def skin_id(session: AsyncSession, name: str) -> int:
    found = await session.scalar(select(Skin.id).where(Skin.market_hash_name == name))
    assert found is not None
    return found


async def price_skins(session: AsyncSession) -> None:
    now = utcnow()
    await add_releve(session, await skin_id(session, REDLINE), COURS, 2259, now)
    await add_releve(session, await skin_id(session, KARAMBIT), ANNONCES_SKINPORT, 98229, now)


async def test_linking_steam_imports_and_groups_inventory(
    client: httpx.AsyncClient, session: AsyncSession, steam: Any
) -> None:
    await register(client)
    await link_steam(client, steam, FIXTURE)
    await price_skins(session)

    data = (await client.get("/inventory")).json()

    names = [s["name"] for s in data["skins"]]
    assert names == [KARAMBIT, REDLINE]  # triés par valeur totale
    redline = data["skins"][1]
    assert redline["count"] == 2
    assert redline["unit_value_cents"] == 2259
    assert redline["total_value_cents"] == 4518
    assert redline["basis"] == "cours"
    assert data["skins"][0]["basis"] == "annonce"
    # La médaille n'a aucun prix : exclue de la liste et du total.
    assert data["excluded_count"] == 1
    assert data["total_value_cents"] == 98229 + 4518


async def test_cheap_skins_are_excluded_from_list_and_total(
    client: httpx.AsyncClient, session: AsyncSession, steam: Any
) -> None:
    await register(client)
    await link_steam(client, steam, FIXTURE)
    await price_skins(session)
    await add_releve(session, await skin_id(session, REDLINE), COURS, 49, utcnow())

    data = (await client.get("/inventory")).json()

    assert [s["name"] for s in data["skins"]] == [KARAMBIT]
    assert data["excluded_count"] == 3
    assert data["total_value_cents"] == 98229


async def test_purchase_price_gives_net_gain(
    client: httpx.AsyncClient, session: AsyncSession, steam: Any
) -> None:
    await register(client)
    await link_steam(client, steam, FIXTURE)
    await price_skins(session)
    inventory = (await client.get("/inventory")).json()
    first, second = inventory["skins"][1]["exemplaires"]

    response = await client.patch(
        f"/exemplaires/{first['id']}",
        json={"purchase_price_cents": 2000, "purchase_date": "2026-11-01"},
    )

    assert response.status_code == 200
    assert response.json()["net_gain_cents"] == 2214 - 2000
    redline = (await client.get("/inventory")).json()["skins"][1]
    assert redline["net_gain_cents"] == 214
    assert redline["exemplaires"][1]["net_gain_cents"] is None

    # Mise à jour partielle : la date reste quand on ne touche qu'au prix.
    await client.patch(f"/exemplaires/{first['id']}", json={"purchase_price_cents": 2100})
    redline = (await client.get("/inventory")).json()["skins"][1]
    assert redline["exemplaires"][0]["purchase_date"] == "2026-11-01"


async def test_sold_exemplaire_leaves_list_but_keeps_purchase_price(
    client: httpx.AsyncClient, session: AsyncSession, steam: Any
) -> None:
    await register(client)
    await link_steam(client, steam, FIXTURE)
    await price_skins(session)
    exemplaire = await session.scalar(select(Exemplaire).where(Exemplaire.steam_asset_id == "1002"))
    assert exemplaire is not None
    exemplaire_id = exemplaire.id
    await client.patch(f"/exemplaires/{exemplaire_id}", json={"purchase_price_cents": 1800})

    sold = copy.deepcopy(FIXTURE)
    sold["assets"] = [a for a in sold["assets"] if a["assetid"] != "1002"]
    user = await session.scalar(select(User))
    assert user is not None
    user.inventory_synced_at = utcnow() - timedelta(minutes=5)
    await session.commit()
    steam.get(INVENTORY_URL).mock(return_value=httpx.Response(200, json=sold))
    refresh = await client.post("/inventory/refresh")

    assert refresh.json() == {"added": 0, "removed": 1, "total": 3}
    redline = (await client.get("/inventory")).json()["skins"][1]
    assert redline["count"] == 1
    session.expire_all()
    kept = await session.get(Exemplaire, exemplaire_id)
    assert kept is not None
    assert kept.removed_at is not None
    assert kept.purchase_price_cents == 1800


async def test_refresh_has_a_cooldown(client: httpx.AsyncClient, steam: Any) -> None:
    await register(client)
    await link_steam(client, steam, FIXTURE)

    assert (await client.post("/inventory/refresh")).status_code == 429


async def test_private_inventory_keeps_steam_id(client: httpx.AsyncClient, steam: Any) -> None:
    await register(client)
    steam.get(INVENTORY_URL).mock(return_value=httpx.Response(403, text="null"))

    response = await client.put("/me/steam", json={"steam": STEAM_ID})

    assert response.status_code == 409
    assert response.json()["detail"] == "inventaire_prive"
    assert (await client.get("/me")).json()["steam_id"] == STEAM_ID


async def test_invalid_steam_id(client: httpx.AsyncClient) -> None:
    await register(client)

    response = await client.put("/me/steam", json={"steam": "nimportequoi"})

    assert response.status_code == 422


async def test_users_never_see_each_other(
    client: httpx.AsyncClient, session: AsyncSession, steam: Any
) -> None:
    await register(client, "a@example.com")
    await link_steam(client, steam, FIXTURE)
    await price_skins(session)
    exemplaire = await session.scalar(select(Exemplaire))
    assert exemplaire is not None
    redline_id = await skin_id(session, REDLINE)

    await client.post("/auth/logout")
    await register(client, "b@example.com")

    assert (await client.get("/inventory")).json()["skins"] == []
    assert (await client.get(f"/skins/{redline_id}")).json()["exemplaires"] == []
    patch = await client.patch(f"/exemplaires/{exemplaire.id}", json={"purchase_price_cents": 1})
    assert patch.status_code == 404
    assert (await client.get("/dashboard")).json()["total_value_cents"] == 0
