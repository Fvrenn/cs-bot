"""Import de l'historique CSFloat des skins suivis, converti en euros (ADR 0004)."""

import asyncio
import logging
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.collector import tracked_skins
from cs_bot_api.marche import upsert_prix_jours
from cs_bot_api.models import HistoriqueImport, SerieJour
from cs_bot_api.sources.change import Taux, fetch_usd_eur
from cs_bot_api.sources.csfloat import CsfloatRateLimited, JourCsfloat, fetch_graph

log = logging.getLogger(__name__)

# CSFloat publie une valeur par jour : un import par jour et par skin suffit.
REFRESH_AFTER = timedelta(hours=20)
# Reste loin de la limite de CSFloat (500 requêtes par fenêtre).
MAX_PER_RUN = 150
PAUSE_SECONDS = 1.5
# Après un premier import réussi, seuls les derniers jours peuvent encore changer.
OVERLAP_DAYS = 3
# Les plus anciennes ventes CSFloat datent de 2020.
RATES_START = date(2019, 1, 1)


async def skins_to_import(
    session: AsyncSession, now: datetime
) -> list[tuple[int, str, date | None]]:
    """Les skins suivis jamais importés ou importés il y a longtemps, les jamais importés d'abord.

    Pour chacun : le premier jour à réécrire, nul pour tout l'historique.
    """
    tracked = await tracked_skins(session)
    imports = {
        i.skin_id: i
        for i in await session.scalars(
            select(HistoriqueImport).where(HistoriqueImport.skin_id.in_(tracked.values()))
        )
    }
    todo: list[tuple[int, str, date | None]] = []
    for name, skin_id in sorted(tracked.items()):
        last = imports.get(skin_id)
        if last is None or not last.ok:
            todo.append((skin_id, name, None))
        elif now - last.fetched_at >= REFRESH_AFTER:
            todo.append((skin_id, name, last.fetched_at.date() - timedelta(days=OVERLAP_DAYS)))
    # Les jamais importés passent d'abord : ce sont eux qui n'ont aucune courbe longue.
    todo.sort(key=lambda item: item[2] is not None)
    return todo[:MAX_PER_RUN]


def to_rows(
    skin_id: int, days: list[JourCsfloat], taux: Taux, since: date | None
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for jour in days:
        if since is not None and jour.day < since:
            continue
        eur = taux.to_eur_cents(jour.usd_cents, jour.day)
        if eur is None or eur <= 0:
            continue
        rows.append(
            {
                "skin_id": skin_id,
                "serie": SerieJour.CSFLOAT,
                "day": jour.day,
                "price_cents": eur,
                "volume": jour.ventes,
            }
        )
    return rows


async def mark_import(session: AsyncSession, skin_id: int, now: datetime, ok: bool) -> None:
    statement = insert(HistoriqueImport).values(skin_id=skin_id, fetched_at=now, ok=ok)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["skin_id"],
            set_={"fetched_at": statement.excluded.fetched_at, "ok": statement.excluded.ok},
        )
    )


async def import_csfloat(
    session: AsyncSession,
    client: httpx.AsyncClient,
    now: datetime,
    pause_seconds: float = PAUSE_SECONDS,
) -> int:
    """Importe l'historique CSFloat des skins à (ré)importer. Renvoie le nombre importé."""
    todo = await skins_to_import(session, now)
    if not todo:
        return 0
    taux = await fetch_usd_eur(client, RATES_START)
    imported = 0
    for index, (skin_id, name, since) in enumerate(todo):
        if index:
            await asyncio.sleep(pause_seconds)
        try:
            days = await fetch_graph(client, name)
        except CsfloatRateLimited:
            log.warning("CSFloat limite les appels : reprise au prochain import")
            break
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            log.warning("Historique CSFloat du skin %s en échec : %s", skin_id, type(exc).__name__)
            await mark_import(session, skin_id, now, ok=False)
            await session.commit()
            continue
        await upsert_prix_jours(session, to_rows(skin_id, days, taux, since))
        await mark_import(session, skin_id, now, ok=True)
        await session.commit()
        imported += 1
    return imported
