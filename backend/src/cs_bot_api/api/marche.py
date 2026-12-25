from fastapi import APIRouter
from sqlalchemy import select

from cs_bot_api.api.schemas import PERIODE_DAYS, Marche, MarcheSkin, Periode
from cs_bot_api.auth import CurrentUser, DbSession
from cs_bot_api.marche import MarketMover, market_movers
from cs_bot_api.models import Exemplaire, Suivi

router = APIRouter()

TOP = 20


@router.get("/marche")
async def marche(user: CurrentUser, session: DbSession, periode: Periode = "24h") -> Marche:
    """Plus fortes hausses et baisses du cours sur tout le catalogue."""
    view = await market_movers(session, PERIODE_DAYS[periode], TOP)
    owned = set(
        await session.scalars(
            select(Exemplaire.skin_id).where(
                Exemplaire.user_id == user.id, Exemplaire.removed_at.is_(None)
            )
        )
    )
    followed = set(await session.scalars(select(Suivi.skin_id).where(Suivi.user_id == user.id)))

    def out(mover: MarketMover) -> MarcheSkin:
        return MarcheSkin(
            skin_id=mover.skin_id,
            name=mover.name,
            icon_url=mover.icon_url,
            prix_cents=mover.prix_cents,
            prix_reference_cents=mover.prix_reference_cents,
            variation=mover.variation,
            volume_7d=mover.volume,
            owned=mover.skin_id in owned,
            suivi=mover.skin_id in followed,
        )

    return Marche(
        periode=periode,
        jour=view.day,
        jour_reference=view.reference_day,
        historique_depuis=view.historique_depuis,
        en_hausse=view.en_hausse,
        en_baisse=view.en_baisse,
        total=view.total,
        variation_mediane=view.variation_mediane,
        hausses=[out(m) for m in view.hausses],
        baisses=[out(m) for m in view.baisses],
    )
