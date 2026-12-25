"""Mouvements après chaque relevé : paliers franchis par le cours, puis un message groupé."""

import logging
from collections import defaultdict
from datetime import datetime

import httpx
from sqlalchemy import delete, select, tuple_, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from cs_bot_api.alerting import NOTIFY_RETRY_WINDOW
from cs_bot_api.discord import (
    DiscordUnavailable,
    InvalidWebhook,
    LigneMouvement,
    mouvement_content,
    mouvement_messages,
    send,
)
from cs_bot_api.models import Exemplaire, Mouvement, Repere, Suivi, User
from cs_bot_api.paliers import franchit, pourcentage
from cs_bot_api.prices import COURS, latest_points
from cs_bot_api.valuation import STALE_AFTER

log = logging.getLogger(__name__)


async def watched_pairs(session: AsyncSession) -> set[tuple[int, int]]:
    """Les couples (utilisateur, skin) possédés (exemplaire actif) ou suivis."""
    rows = await session.execute(
        union(
            select(Exemplaire.user_id, Exemplaire.skin_id).where(Exemplaire.removed_at.is_(None)),
            select(Suivi.user_id, Suivi.skin_id),
        )
    )
    return {(user_id, skin_id) for user_id, skin_id in rows}


async def detect_mouvements(session: AsyncSession, now: datetime, threshold_cents: int) -> None:
    pairs = await watched_pairs(session)
    paliers: dict[int, int | None] = {
        user_id: palier
        for user_id, palier in await session.execute(select(User.id, User.palier_bps))
    }
    cours = await latest_points(session, {skin_id for _, skin_id in pairs}, COURS)
    reperes = {(r.user_id, r.skin_id): r for r in await session.scalars(select(Repere))}

    for user_id, skin_id in sorted(pairs):
        palier = paliers.get(user_id)
        point = cours.get(skin_id)
        if palier is None or point is None:
            continue
        # Un prix ancien ou sous le seuil d'exclusion ne bouge rien : bruit, ou plus de ventes.
        if now - point.observed_at > STALE_AFTER or point.price_cents < threshold_cents:
            continue
        repere = reperes.get((user_id, skin_id))
        if repere is None:
            # Premier cours connu : le repère se pose sans message.
            session.add(
                Repere(
                    user_id=user_id, skin_id=skin_id, prix_cents=point.price_cents, updated_at=now
                )
            )
        elif franchit(repere.prix_cents, point.price_cents, palier):
            session.add(
                Mouvement(
                    user_id=user_id,
                    skin_id=skin_id,
                    prix_avant_cents=repere.prix_cents,
                    prix_apres_cents=point.price_cents,
                    created_at=now,
                )
            )
            repere.prix_cents = point.price_cents
            repere.updated_at = now

    # Un skin vendu ou plus suivi repartira d'un nouveau repère s'il revient.
    orphans = [key for key in reperes if key not in pairs]
    if orphans:
        await session.execute(
            delete(Repere).where(tuple_(Repere.user_id, Repere.skin_id).in_(orphans))
        )
    await session.commit()


async def notify_mouvements(
    session: AsyncSession, client: httpx.AsyncClient, now: datetime, app_url: str | None
) -> None:
    pending = (
        await session.scalars(
            select(Mouvement)
            .join(User)
            .options(selectinload(Mouvement.user), selectinload(Mouvement.skin))
            .where(
                Mouvement.notifie_at.is_(None),
                Mouvement.created_at >= now - NOTIFY_RETRY_WINDOW,
                User.discord_webhook_url.is_not(None),
                User.palier_bps.is_not(None),
            )
            .order_by(Mouvement.id)
        )
    ).all()
    by_user: dict[int, list[Mouvement]] = defaultdict(list)
    for mouvement in pending:
        by_user[mouvement.user_id].append(mouvement)

    link = f"{app_url.rstrip('/')}/" if app_url else None
    for user_id, mouvements in by_user.items():
        url = mouvements[0].user.discord_webhook_url
        assert url is not None
        lignes = [
            LigneMouvement(
                skin_name=m.skin.market_hash_name,
                avant_cents=m.prix_avant_cents,
                apres_cents=m.prix_apres_cents,
                pourcentage=pourcentage(m.prix_avant_cents, m.prix_apres_cents),
            )
            for m in mouvements
        ]
        order = sorted(range(len(lignes)), key=lambda i: -abs(lignes[i].pourcentage))
        lignes = [lignes[i] for i in order]
        mouvements = [mouvements[i] for i in order]
        for group in mouvement_messages(lignes, link):
            try:
                await send(client, url, mouvement_content([lignes[i] for i in group], link))
            except (InvalidWebhook, DiscordUnavailable) as exc:
                log.warning(
                    "Message Discord des mouvements raté pour l'utilisateur %s : %s",
                    user_id,
                    type(exc).__name__,
                )
                break
            for i in group:
                mouvements[i].notifie_at = now
            await session.commit()


async def check_mouvements(
    session: AsyncSession,
    client: httpx.AsyncClient,
    now: datetime,
    app_url: str | None,
    threshold_cents: int,
) -> None:
    await detect_mouvements(session, now, threshold_cents)
    await notify_mouvements(session, client, now, app_url)
