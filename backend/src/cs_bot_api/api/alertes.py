from collections.abc import Sequence
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from cs_bot_api.alerting import current_prices
from cs_bot_api.api.schemas import AlerteIn, AlerteOut
from cs_bot_api.api.skins import can_see_skin
from cs_bot_api.auth import CurrentUser, DbSession
from cs_bot_api.models import Alerte, Sens, SerieAlerte

router = APIRouter()

MAX_ALERTES = 200


async def load_alertes(session: AsyncSession, user_id: int, *where: Any) -> Sequence[Alerte]:
    """Les alertes d'un utilisateur, déclenchées d'abord."""
    return (
        await session.scalars(
            select(Alerte)
            .options(selectinload(Alerte.skin))
            .where(Alerte.user_id == user_id, *where)
            .order_by(Alerte.declenchee_at.desc().nulls_last(), Alerte.id.desc())
        )
    ).all()


async def alertes_out(session: AsyncSession, alertes: Sequence[Alerte]) -> list[AlerteOut]:
    prices = await current_prices(session, alertes)
    result = []
    for alerte in alertes:
        point = prices[alerte.id]
        result.append(
            AlerteOut(
                id=alerte.id,
                skin_id=alerte.skin_id,
                name=alerte.skin.market_hash_name,
                icon_url=alerte.skin.icon_url,
                sens=Sens(alerte.sens),
                serie=SerieAlerte(alerte.serie),
                seuil_cents=alerte.seuil_cents,
                created_at=alerte.created_at,
                declenchee_at=alerte.declenchee_at,
                prix_declenchement_cents=alerte.prix_declenchement_cents,
                notifiee=alerte.notifiee_at is not None,
                prix_actuel_cents=point.price_cents if point else None,
                prix_actuel_at=point.observed_at if point else None,
            )
        )
    return result


async def owned_alerte(session: AsyncSession, user_id: int, alerte_id: int) -> Alerte:
    found = await load_alertes(session, user_id, Alerte.id == alerte_id)
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "alerte_introuvable")
    return found[0]


async def alerte_out(session: AsyncSession, user_id: int, alerte_id: int) -> AlerteOut:
    return (await alertes_out(session, [await owned_alerte(session, user_id, alerte_id)]))[0]


@router.get("/alertes")
async def list_alertes(user: CurrentUser, session: DbSession) -> list[AlerteOut]:
    return await alertes_out(session, await load_alertes(session, user.id))


@router.post("/alertes", status_code=status.HTTP_201_CREATED)
async def create_alerte(body: AlerteIn, user: CurrentUser, session: DbSession) -> AlerteOut:
    if not await can_see_skin(session, user.id, body.skin_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "skin_introuvable")
    count = await session.scalar(select(func.count()).where(Alerte.user_id == user.id))
    if (count or 0) >= MAX_ALERTES:
        raise HTTPException(status.HTTP_409_CONFLICT, "trop_d_alertes")
    alerte = Alerte(
        user_id=user.id,
        skin_id=body.skin_id,
        sens=body.sens,
        serie=body.serie,
        seuil_cents=body.seuil_cents,
    )
    session.add(alerte)
    await session.commit()
    return await alerte_out(session, user.id, alerte.id)


@router.delete("/alertes/{alerte_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_alerte(alerte_id: int, user: CurrentUser, session: DbSession) -> None:
    await session.delete(await owned_alerte(session, user.id, alerte_id))
    await session.commit()


@router.post("/alertes/{alerte_id}/rearmer")
async def rearm_alerte(alerte_id: int, user: CurrentUser, session: DbSession) -> AlerteOut:
    alerte = await owned_alerte(session, user.id, alerte_id)
    alerte.declenchee_at = None
    alerte.prix_declenchement_cents = None
    alerte.notifiee_at = None
    await session.commit()
    return await alerte_out(session, user.id, alerte_id)
