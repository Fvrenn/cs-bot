import logging
from datetime import datetime

import httpx
from sqlalchemy import ColumnElement, Select, exists, func, select, true, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from cs_bot_api.marche import record_market_day
from cs_bot_api.models import Alerte, CollectionRun, Exemplaire, Releve, Skin, Source, Suivi
from cs_bot_api.sources.base import PriceSource

log = logging.getLogger(__name__)

# Les noms de cette source forment le catalogue : c'est elle qui donne le cours.
CATALOGUE_SOURCE = Source.SKINPORT
# Reste sous la limite de paramètres d'une requête PostgreSQL.
CATALOGUE_BATCH = 5000


async def tracked_skins(session: AsyncSession) -> dict[str, int]:
    """Les skins possédés (exemplaire actif), suivis ou visés par une alerte."""
    ids = union(
        select(Exemplaire.skin_id).where(Exemplaire.removed_at.is_(None)),
        select(Suivi.skin_id),
        select(Alerte.skin_id),
    ).subquery()
    rows = await session.execute(
        select(Skin.market_hash_name, Skin.id).where(Skin.id.in_(select(ids.c.skin_id)))
    )
    return {name: skin_id for name, skin_id in rows}


async def has_new_tracked_skins(session: AsyncSession) -> bool:
    """Un exemplaire, un suivi ou une alerte est apparu après le dernier relevé.

    Son skin n'a peut-être encore aucun prix : un relevé de rattrapage s'impose.
    """
    last_run = await session.scalar(select(func.max(CollectionRun.started_at)))

    def after_last_run(column: InstrumentedAttribute[datetime]) -> ColumnElement[bool]:
        return column > last_run if last_run is not None else true()

    newer: list[Select[int]] = [
        select(Exemplaire.id).where(
            Exemplaire.removed_at.is_(None), after_last_run(Exemplaire.first_seen_at)
        ),
        select(Suivi.skin_id).where(after_last_run(Suivi.created_at)),
        select(Alerte.id).where(after_last_run(Alerte.created_at)),
    ]
    for query in newer:
        if await session.scalar(select(exists(query))):
            return True
    return False


async def register_catalogue(session: AsyncSession, names: set[str]) -> int:
    """Enregistre comme skins les noms encore inconnus. Renvoie le nombre de nouveaux."""
    known = set(await session.scalars(select(Skin.market_hash_name)))
    missing = sorted(names - known)
    for start in range(0, len(missing), CATALOGUE_BATCH):
        batch = missing[start : start + CATALOGUE_BATCH]
        await session.execute(
            insert(Skin)
            .values([{"market_hash_name": name} for name in batch])
            .on_conflict_do_nothing(index_elements=["market_hash_name"])
        )
    return len(missing)


async def collect(
    session: AsyncSession, source: PriceSource, client: httpx.AsyncClient, now: datetime
) -> CollectionRun:
    """Relève une source et enregistre les prix des skins relevés. Une erreur reste dans le run."""
    run = CollectionRun(source=source.name, started_at=now, ok=False, points=0)
    session.add(run)
    await session.commit()
    try:
        quotes = await source.fetch(client)
        if source.name == CATALOGUE_SOURCE:
            await register_catalogue(session, {q.market_hash_name for q in quotes})
            await record_market_day(session, quotes, now)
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
