from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.models import Exemplaire, Skin, User
from cs_bot_api.steam import InventoryItem


@dataclass(frozen=True)
class SyncResult:
    added: int
    removed: int
    total: int


async def upsert_skins(session: AsyncSession, items: list[InventoryItem]) -> dict[str, Skin]:
    icons = {item.market_hash_name: item.icon_url for item in items}
    if not icons:
        return {}
    await session.execute(
        insert(Skin)
        .values([{"market_hash_name": name, "icon_url": icon} for name, icon in icons.items()])
        .on_conflict_do_nothing(index_elements=["market_hash_name"])
    )
    skins = (await session.scalars(select(Skin).where(Skin.market_hash_name.in_(icons)))).all()
    for skin in skins:
        skin.icon_url = icons[skin.market_hash_name] or skin.icon_url
    return {skin.market_hash_name: skin for skin in skins}


async def sync_inventory(
    session: AsyncSession, user: User, items: list[InventoryItem], now: datetime
) -> SyncResult:
    """Aligne les exemplaires de l'utilisateur sur son inventaire Steam.

    Un exemplaire disparu est marqué retiré, jamais supprimé : son prix d'achat reste en base,
    et il redevient actif s'il réapparaît avec le même identifiant Steam.
    """
    skins = await upsert_skins(session, items)
    existing = {
        e.steam_asset_id: e
        for e in await session.scalars(select(Exemplaire).where(Exemplaire.user_id == user.id))
    }
    seen = set()
    added = 0
    for item in items:
        seen.add(item.asset_id)
        exemplaire = existing.get(item.asset_id)
        if exemplaire is None:
            session.add(
                Exemplaire(
                    user_id=user.id,
                    skin_id=skins[item.market_hash_name].id,
                    steam_asset_id=item.asset_id,
                    first_seen_at=now,
                )
            )
            added += 1
        elif exemplaire.removed_at is not None:
            exemplaire.removed_at = None
            added += 1

    removed = 0
    for asset_id, exemplaire in existing.items():
        if asset_id not in seen and exemplaire.removed_at is None:
            exemplaire.removed_at = now
            removed += 1

    user.inventory_synced_at = now
    await session.commit()
    return SyncResult(added=added, removed=removed, total=len(seen))
