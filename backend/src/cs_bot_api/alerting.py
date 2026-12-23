"""Contrôle des alertes après chaque relevé, puis envoi des messages Discord."""

import logging
from collections.abc import Sequence
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from cs_bot_api.alerts import Action, decide
from cs_bot_api.discord import DiscordUnavailable, InvalidWebhook, alert_message, send
from cs_bot_api.models import Alerte, Sens, SerieAlerte
from cs_bot_api.prices import ANNONCES_SKINPORT, COURS, Serie, latest_points
from cs_bot_api.valuation import STALE_AFTER, Point

log = logging.getLogger(__name__)

SERIES: dict[SerieAlerte, Serie] = {
    SerieAlerte.COURS: COURS,
    SerieAlerte.ANNONCE_SKINPORT: ANNONCES_SKINPORT,
}
# Un message raté repart à chaque relevé pendant ce délai, puis on abandonne.
NOTIFY_RETRY_WINDOW = timedelta(hours=24)


async def current_prices(
    session: AsyncSession, alertes: Sequence[Alerte]
) -> dict[int, Point | None]:
    """Le dernier relevé de la série de chaque alerte, par identifiant d'alerte."""
    latest: dict[SerieAlerte, dict[int, Point]] = {}
    for serie_alerte, serie in SERIES.items():
        skin_ids = {a.skin_id for a in alertes if a.serie == serie_alerte}
        latest[serie_alerte] = await latest_points(session, skin_ids, serie)
    return {a.id: latest[SerieAlerte(a.serie)].get(a.skin_id) for a in alertes}


def skin_link(app_url: str | None, skin_id: int) -> str | None:
    return f"{app_url.rstrip('/')}/skins/{skin_id}" if app_url else None


async def check_alerts(
    session: AsyncSession, client: httpx.AsyncClient, now: datetime, app_url: str | None
) -> None:
    alertes = (
        await session.scalars(
            select(Alerte)
            .options(selectinload(Alerte.user), selectinload(Alerte.skin))
            .order_by(Alerte.id)
        )
    ).all()
    prices = await current_prices(session, alertes)
    for alerte in alertes:
        point = prices[alerte.id]
        # Un prix ancien ne déclenche rien : la source ne relève plus ce skin.
        if point is None or now - point.observed_at > STALE_AFTER:
            continue
        action = decide(
            Sens(alerte.sens),
            alerte.seuil_cents,
            alerte.declenchee_at is not None,
            point.price_cents,
        )
        if action is Action.DECLENCHER:
            alerte.declenchee_at = now
            alerte.prix_declenchement_cents = point.price_cents
            alerte.notifiee_at = None
        elif action is Action.REARMER:
            alerte.declenchee_at = None
            alerte.prix_declenchement_cents = None
            alerte.notifiee_at = None
    await session.commit()

    for alerte in alertes:
        url = alerte.user.discord_webhook_url
        if (
            url is None
            or alerte.declenchee_at is None
            or alerte.prix_declenchement_cents is None
            or alerte.notifiee_at is not None
            or now - alerte.declenchee_at > NOTIFY_RETRY_WINDOW
        ):
            continue
        content = alert_message(
            alerte.skin.market_hash_name,
            Sens(alerte.sens),
            SerieAlerte(alerte.serie),
            alerte.seuil_cents,
            alerte.prix_declenchement_cents,
            skin_link(app_url, alerte.skin_id),
        )
        try:
            await send(client, url, content)
        except (InvalidWebhook, DiscordUnavailable) as exc:
            log.warning("Message Discord raté pour l'alerte %s : %s", alerte.id, type(exc).__name__)
            continue
        alerte.notifiee_at = now
        await session.commit()
