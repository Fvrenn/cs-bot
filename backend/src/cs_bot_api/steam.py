"""Inventaire Steam public (CS2, appid 730) et lecture du Steam ID saisi par l'utilisateur."""

import re
from dataclasses import dataclass
from typing import Any

import httpx

from cs_bot_api.sources.base import USER_AGENT

COMMUNITY = "https://steamcommunity.com"
ICON_BASE = "https://community.cloudflare.steamstatic.com/economy/image/"
PAGE_SIZE = 1000

_STEAM_ID64 = re.compile(r"^7656119\d{10}$")
_PROFILE_URL = re.compile(r"steamcommunity\.com/profiles/(7656119\d{10})(?:[/?#]|$)")
_CUSTOM_URL = re.compile(r"steamcommunity\.com/id/([A-Za-z0-9_-]{2,32})(?:[/?#]|$)")
_XML_ID = re.compile(r"<steamID64>(7656119\d{10})</steamID64>")


class SteamError(Exception):
    pass


class InvalidSteamId(SteamError):
    pass


class InventoryPrivate(SteamError):
    pass


class SteamRateLimited(SteamError):
    pass


@dataclass(frozen=True)
class InventoryItem:
    asset_id: str
    market_hash_name: str
    icon_url: str


async def resolve_steam_id(client: httpx.AsyncClient, text: str) -> str:
    """Accepte un SteamID64 ou une URL de profil Steam (/profiles/… ou /id/…)."""
    text = text.strip()
    if _STEAM_ID64.match(text):
        return text
    if match := _PROFILE_URL.search(text):
        return match.group(1)
    if match := _CUSTOM_URL.search(text):
        response = await client.get(
            f"{COMMUNITY}/id/{match.group(1)}/",
            params={"xml": "1"},
            headers={"User-Agent": USER_AGENT},
            timeout=20,
        )
        if response.status_code == 200 and (found := _XML_ID.search(response.text)):
            return found.group(1)
    raise InvalidSteamId(text)


def parse_inventory(payload: dict[str, Any]) -> list[InventoryItem]:
    descriptions = {(d["classid"], d["instanceid"]): d for d in payload.get("descriptions") or []}
    items = []
    for asset in payload.get("assets") or []:
        description = descriptions.get((asset["classid"], asset["instanceid"]))
        if description is None:
            continue
        items.append(
            InventoryItem(
                asset_id=str(asset["assetid"]),
                market_hash_name=description["market_hash_name"],
                icon_url=ICON_BASE + description.get("icon_url", ""),
            )
        )
    return items


async def fetch_inventory(client: httpx.AsyncClient, steam_id: str) -> list[InventoryItem]:
    items: list[InventoryItem] = []
    params = {"l": "english", "count": str(PAGE_SIZE)}
    while True:
        response = await client.get(
            f"{COMMUNITY}/inventory/{steam_id}/730/2",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=30,
        )
        if response.status_code in (401, 403):
            raise InventoryPrivate(steam_id)
        if response.status_code == 429:
            raise SteamRateLimited(steam_id)
        response.raise_for_status()
        payload = response.json()
        if not payload or not payload.get("success"):
            raise InventoryPrivate(steam_id)
        items.extend(parse_inventory(payload))
        if not payload.get("more_items"):
            return items
        params = {**params, "start_assetid": str(payload["last_assetid"])}
