import logging
from datetime import datetime

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.models import CollectionRun, Exemplaire, Releve, Skin
from cs_bot_api.sources.base import PriceSource

log = logging.getLogger(__name__)


async def tracked_skins(session: AsyncSession) -> dict[str, int]:
    """Les skins dont au moins un utilisateur possède un exemplaire actif."""
    rows = await session.execute(
        select(Skin.market_hash_name, Skin.id)
        .join(Exemplaire, Exemplaire.skin_id == Skin.id)
        .where(Exemplaire.removed_at.is_(None))
        .distinct()
    )
    return {name: skin_id for name, skin_id in rows}


async def has_new_exemplaires(session: AsyncSession) -> bool:
    """Un exemplaire actif est apparu après le dernier relevé : il n'a encore aucun prix."""
    last_run = await session.scalar(select(func.max(CollectionRun.started_at)))
    query = select(Exemplaire.id).where(Exemplaire.removed_at.is_(None))
    if last_run is not None:
        query = query.where(Exemplaire.first_seen_at > last_run)
    return await session.scalar(query.limit(1)) is not None


async def collect(
    session: AsyncSession, source: PriceSource, client: httpx.AsyncClient, now: datetime
) -> CollectionRun:
    """Relève une source et enregistre les prix des skins suivis. Une erreur reste dans le run."""
    run = CollectionRun(source=source.name, started_at=now, ok=False, points=0)
    session.add(run)
    await session.commit()
    try:
        quotes = await source.fetch(client)
        tracked = await tracked_skins(session)
        releves = [
            Releve(
                skin_id=tracked[q.market_hash_name],
                source=source.name,
                type_prix=q.type_prix,
                fenetre=q.fenetre,
                price_cents=q.price_cents,
                volume=q.volume,
                currency="EUR",
                observed_at=now,
            )
            for q in quotes
            if q.market_hash_name in tracked
        ]
        session.add_all(releves)
        run.ok = True
        run.points = len(releves)
    except Exception as exc:  # une source en panne ne doit pas bloquer les autres
        await session.rollback()
        log.exception("Relevé %s en échec", source.name)
        run.error = f"{type(exc).__name__}: {exc}"[:1000]
    run.finished_at = datetime.now(now.tzinfo)
    session.add(run)
    await session.commit()
    return run
