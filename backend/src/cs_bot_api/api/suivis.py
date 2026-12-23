from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from cs_bot_api.api.holdings import VARIATION_LOOKBACK
from cs_bot_api.api.schemas import CatalogueItem, SuiviOut
from cs_bot_api.auth import CurrentUser, DbSession
from cs_bot_api.models import Exemplaire, Skin, Suivi
from cs_bot_api.prices import COURS, series_since, valuations
from cs_bot_api.valuation import variation

router = APIRouter()

CATALOGUE_LIMIT = 20
MAX_SUIVIS = 200


def like_term(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@router.get("/catalogue")
async def search_catalogue(
    _: CurrentUser, session: DbSession, q: str = Query(min_length=2, max_length=100)
) -> list[CatalogueItem]:
    """Recherche par mots : « redline field » trouve « AK-47 | Redline (Field-Tested) »."""
    query = select(Skin)
    for term in q.split():
        query = query.where(Skin.market_hash_name.ilike(like_term(term), escape="\\"))
    skins = await session.scalars(
        query.order_by(func.length(Skin.market_hash_name), Skin.market_hash_name).limit(
            CATALOGUE_LIMIT
        )
    )
    return [
        CatalogueItem(skin_id=s.id, name=s.market_hash_name, icon_url=s.icon_url) for s in skins
    ]


@router.get("/suivis")
async def list_suivis(user: CurrentUser, session: DbSession) -> list[SuiviOut]:
    suivis = (
        await session.scalars(
            select(Suivi)
            .options(selectinload(Suivi.skin))
            .where(Suivi.user_id == user.id)
            .order_by(Suivi.created_at.desc())
        )
    ).all()
    now = datetime.now(UTC)
    ids = [s.skin_id for s in suivis]
    values = await valuations(session, ids, now)
    cours = await series_since(session, ids, COURS, now - VARIATION_LOOKBACK)
    owned = set(
        await session.scalars(
            select(Exemplaire.skin_id).where(
                Exemplaire.user_id == user.id,
                Exemplaire.removed_at.is_(None),
                Exemplaire.skin_id.in_(ids),
            )
        )
    )
    result = []
    for suivi in suivis:
        value = values[suivi.skin_id]
        result.append(
            SuiviOut(
                skin_id=suivi.skin_id,
                name=suivi.skin.market_hash_name,
                icon_url=suivi.skin.icon_url,
                unit_value_cents=value.price_cents if value else None,
                basis=value.basis if value else None,
                as_of=value.as_of if value else None,
                stale=value.stale if value else False,
                variation_7d=variation(cours[suivi.skin_id], now, 7),
                owned=suivi.skin_id in owned,
            )
        )
    return result


@router.put("/suivis/{skin_id}", status_code=status.HTTP_204_NO_CONTENT)
async def follow(skin_id: int, user: CurrentUser, session: DbSession) -> None:
    if await session.get(Skin, skin_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "skin_introuvable")
    count = await session.scalar(select(func.count()).where(Suivi.user_id == user.id))
    if (count or 0) >= MAX_SUIVIS:
        raise HTTPException(status.HTTP_409_CONFLICT, "trop_de_suivis")
    await session.execute(
        insert(Suivi).values(user_id=user.id, skin_id=skin_id).on_conflict_do_nothing()
    )
    await session.commit()


@router.delete("/suivis/{skin_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unfollow(skin_id: int, user: CurrentUser, session: DbSession) -> None:
    await session.execute(delete(Suivi).where(Suivi.user_id == user.id, Suivi.skin_id == skin_id))
    await session.commit()
