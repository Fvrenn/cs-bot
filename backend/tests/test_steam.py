import json
from pathlib import Path

import httpx
import pytest
import respx

from cs_bot_api.steam import (
    InvalidSteamId,
    InventoryPrivate,
    SteamRateLimited,
    fetch_inventory,
    parse_inventory,
    resolve_steam_id,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "steam_inventory_730.json").read_text(encoding="utf-8")
)
STEAM_ID = "76561198000000001"
INVENTORY_URL = f"https://steamcommunity.com/inventory/{STEAM_ID}/730/2"


def test_parse_inventory_gives_one_item_per_asset() -> None:
    items = parse_inventory(FIXTURE)

    assert [i.asset_id for i in items] == ["1001", "1002", "1003", "1004"]
    assert items[0].market_hash_name == "AK-47 | Redline (Field-Tested)"
    assert items[0].icon_url.endswith("/economy/image/icon-redline")
    assert items[2].market_hash_name == "★ Karambit | Doppler (Factory New)"


@pytest.mark.parametrize(
    "text",
    [
        STEAM_ID,
        f"  {STEAM_ID} ",
        f"https://steamcommunity.com/profiles/{STEAM_ID}",
        f"https://steamcommunity.com/profiles/{STEAM_ID}/inventory/#730",
    ],
)
async def test_resolve_steam_id_without_network(text: str) -> None:
    async with httpx.AsyncClient() as client:
        assert await resolve_steam_id(client, text) == STEAM_ID


@respx.mock
async def test_resolve_custom_profile_url() -> None:
    respx.get("https://steamcommunity.com/id/fvrenn/").mock(
        return_value=httpx.Response(
            200, text=f"<profile><steamID64>{STEAM_ID}</steamID64></profile>"
        )
    )

    async with httpx.AsyncClient() as client:
        assert await resolve_steam_id(client, "https://steamcommunity.com/id/fvrenn") == STEAM_ID


@respx.mock
async def test_unknown_custom_profile_is_invalid() -> None:
    respx.get("https://steamcommunity.com/id/personne/").mock(
        return_value=httpx.Response(200, text="<response><error>Not found</error></response>")
    )

    async with httpx.AsyncClient() as client:
        with pytest.raises(InvalidSteamId):
            await resolve_steam_id(client, "https://steamcommunity.com/id/personne/")


@pytest.mark.parametrize("text", ["", "hello", "12345", "https://example.com/profiles/1"])
async def test_garbage_is_invalid(text: str) -> None:
    async with httpx.AsyncClient() as client:
        with pytest.raises(InvalidSteamId):
            await resolve_steam_id(client, text)


@respx.mock
async def test_fetch_inventory_follows_pages() -> None:
    page1 = {**FIXTURE, "assets": FIXTURE["assets"][:2], "more_items": 1, "last_assetid": "1002"}
    page2 = {**FIXTURE, "assets": FIXTURE["assets"][2:]}
    route = respx.get(INVENTORY_URL).mock(
        side_effect=[httpx.Response(200, json=page1), httpx.Response(200, json=page2)]
    )

    async with httpx.AsyncClient() as client:
        items = await fetch_inventory(client, STEAM_ID)

    assert len(items) == 4
    assert route.calls[1].request.url.params["start_assetid"] == "1002"


@respx.mock
async def test_private_inventory() -> None:
    respx.get(INVENTORY_URL).mock(return_value=httpx.Response(403, text="null"))

    async with httpx.AsyncClient() as client:
        with pytest.raises(InventoryPrivate):
            await fetch_inventory(client, STEAM_ID)


@respx.mock
async def test_rate_limited_inventory() -> None:
    respx.get(INVENTORY_URL).mock(return_value=httpx.Response(429))

    async with httpx.AsyncClient() as client:
        with pytest.raises(SteamRateLimited):
            await fetch_inventory(client, STEAM_ID)
