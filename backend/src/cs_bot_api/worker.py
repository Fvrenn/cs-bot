"""Worker de relevés. Doit tourner en UN SEUL exemplaire, sinon les relevés sont doublés.

- toutes les heures : relève chaque source (et le cours du jour de tout le catalogue),
  met à jour la valeur du jour de chaque utilisateur, puis contrôle les alertes et
  les mouvements et envoie les messages Discord ;
- toutes les 5 min : relevé de rattrapage si un inventaire, un suivi ou une alerte
  est apparu depuis le dernier relevé, pour ne pas attendre l'heure suivante ;
- toutes les 15 min : importe l'historique CSFloat des skins suivis qui n'en ont pas
  ou dont l'import date de plus de 20 h ;
- toutes les 6 h : réimporte l'inventaire Steam de chaque utilisateur.
"""

import asyncio
import logging
import signal
from datetime import UTC, datetime, timedelta

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import func, select

from cs_bot_api.alerting import check_alerts
from cs_bot_api.collector import collect, has_new_tracked_skins
from cs_bot_api.config import get_settings
from cs_bot_api.db import get_sessionmaker
from cs_bot_api.healthcheck import HEARTBEAT
from cs_bot_api.historique import import_csfloat
from cs_bot_api.inventory import sync_inventory
from cs_bot_api.logs import configure_logging
from cs_bot_api.models import CollectionRun, User
from cs_bot_api.mouvements import check_mouvements
from cs_bot_api.portfolio import snapshot_portfolio
from cs_bot_api.sources.base import PriceSource
from cs_bot_api.sources.market_csgo import MarketCsgo
from cs_bot_api.sources.skinport import Skinport
from cs_bot_api.steam import fetch_inventory

log = logging.getLogger("cs_bot_api.worker")

SOURCES: list[PriceSource] = [Skinport(), MarketCsgo()]
# Pause entre deux inventaires : l'endpoint Steam bloque vite les rafales.
INVENTORY_PAUSE_SECONDS = 10
# Délai maximal avant les premiers prix d'un inventaire importé entre deux relevés.
CATCH_UP_MINUTES = 5
HISTORY_MINUTES = 15
# Le relevé horaire et le rattrapage ne doivent jamais tourner en même temps.
COLLECT_LOCK = asyncio.Lock()


def heartbeat() -> None:
    HEARTBEAT.touch()


async def collect_all(client: httpx.AsyncClient) -> None:
    settings = get_settings()
    async with COLLECT_LOCK, get_sessionmaker()() as session:
        now = datetime.now(UTC).replace(second=0, microsecond=0)
        for source in SOURCES:
            run = await collect(session, source, client, now)
            log.info("Relevé %s : ok=%s, %s points", source.name, run.ok, run.points)
        user_ids = (await session.scalars(select(User.id))).all()
        for user_id in user_ids:
            await snapshot_portfolio(session, user_id, now, settings)
        await check_alerts(session, client, now, settings.app_url)
        await check_mouvements(
            session, client, now, settings.app_url, settings.exclusion_threshold_cents
        )


async def catch_up(client: httpx.AsyncClient) -> None:
    async with get_sessionmaker()() as session:
        if not await has_new_tracked_skins(session):
            return
    log.info("Nouveaux skins à relever depuis le dernier relevé : relevé de rattrapage")
    await collect_all(client)


async def import_histories(client: httpx.AsyncClient) -> None:
    async with get_sessionmaker()() as session:
        try:
            count = await import_csfloat(session, client, datetime.now(UTC))
        except Exception:
            await session.rollback()
            log.exception("Historique CSFloat : échec")
            return
    if count:
        log.info("Historique CSFloat importé pour %s skins", count)


async def sync_all_inventories(client: httpx.AsyncClient) -> None:
    async with get_sessionmaker()() as session:
        users = (await session.scalars(select(User).where(User.steam_id.is_not(None)))).all()
        for user in users:
            try:
                assert user.steam_id is not None
                items = await fetch_inventory(client, user.steam_id)
                result = await sync_inventory(session, user, items, datetime.now(UTC))
                log.info("Inventaire %s : %s", user.id, result)
            except Exception:
                await session.rollback()
                log.exception("Inventaire %s : échec", user.id)
            await asyncio.sleep(INVENTORY_PAUSE_SECONDS)


async def last_run_age() -> timedelta | None:
    async with get_sessionmaker()() as session:
        last = await session.scalar(select(func.max(CollectionRun.started_at)))
    return datetime.now(UTC) - last if last else None


async def main() -> None:
    configure_logging()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows : Ctrl+C lève KeyboardInterrupt
            pass

    async with httpx.AsyncClient() as client:
        scheduler = AsyncIOScheduler(timezone="UTC")
        # Minute 7 avec du jitter : jamais pile sur l'expiration du cache Skinport.
        scheduler.add_job(
            collect_all,
            "cron",
            minute=7,
            jitter=120,
            args=[client],
            max_instances=1,
            coalesce=True,
            id="collect",
        )
        scheduler.add_job(
            sync_all_inventories,
            "interval",
            hours=6,
            args=[client],
            max_instances=1,
            coalesce=True,
            id="inventories",
            next_run_time=datetime.now(UTC) + timedelta(minutes=1),
        )
        scheduler.add_job(
            catch_up,
            "interval",
            minutes=CATCH_UP_MINUTES,
            args=[client],
            max_instances=1,
            coalesce=True,
            id="catch_up",
        )
        scheduler.add_job(
            import_histories,
            "interval",
            minutes=HISTORY_MINUTES,
            args=[client],
            max_instances=1,
            coalesce=True,
            id="histories",
            next_run_time=datetime.now(UTC) + timedelta(minutes=2),
        )
        scheduler.add_job(heartbeat, "interval", minutes=1, id="heartbeat")
        heartbeat()
        scheduler.start()
        age = await last_run_age()
        if age is None or age > timedelta(minutes=50):
            await collect_all(client)
        log.info("Worker démarré")
        await stop.wait()
        log.info("Arrêt du worker")
        scheduler.shutdown(wait=True)


if __name__ == "__main__":
    asyncio.run(main())
