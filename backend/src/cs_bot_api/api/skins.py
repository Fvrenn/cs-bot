from datetime import UTC, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.api.schemas import (
    CurvePoint,
    Curves,
    Estimate,
    ExemplaireOut,
    Historique,
    SkinDetail,
    SkinStats,
)
from cs_bot_api.auth import AppSettings, CurrentUser, DbSession
from cs_bot_api.models import Exemplaire, SerieJour, Skin, Suivi
from cs_bot_api.prices import (
    ANNONCES_MARKET_CSGO,
    ANNONCES_SKINPORT,
    COURS,
    Serie,
    daily_points,
    latest_points,
    series_since,
)
from cs_bot_api.series import daily_last, rolling_median, with_gaps
from cs_bot_api.valuation import (
    Point,
    drawdown_from_peak,
    net_gain,
    peak,
    value_skin,
    variation,
)

router = APIRouter()

Period = Literal["7d", "30d", "90d", "all"]
PERIOD_DAYS = {"7d": 7, "30d": 30, "90d": 90}
HOURLY_GAP = timedelta(hours=2)
DAILY_GAP = timedelta(days=2)
# Au-delà, la courbe passe à un point par jour pour rester légère.
HOURLY_MAX_SPAN = timedelta(days=90)
# CSFloat n'a pas de vente tous les jours sur les skins rares : on ne coupe qu'après une semaine.
HISTORY_GAP = timedelta(days=7)
SMOOTHING = timedelta(days=7)


def curve(points: list[Point]) -> list[CurvePoint]:
    if points and points[-1].observed_at - points[0].observed_at > HOURLY_MAX_SPAN:
        series = with_gaps(daily_last(points), DAILY_GAP)
    else:
        series = with_gaps(points, HOURLY_GAP)
    return [CurvePoint(t=t, v=v) for t, v in series]


async def is_followed(session: AsyncSession, user_id: int, skin_id: int) -> bool:
    query = select(Suivi.skin_id).where(Suivi.user_id == user_id, Suivi.skin_id == skin_id)
    return bool(await session.scalar(select(exists(query))))


@router.get("/skins/{skin_id}")
async def skin_detail(
    skin_id: int,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    period: Period = "30d",
) -> SkinDetail:
    # Tout skin du catalogue s'ouvre : ses prix sont publics, les exemplaires restent les siens.
    skin = await session.get(Skin, skin_id)
    if skin is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "skin_introuvable")
    mine = (
        await session.scalars(
            select(Exemplaire)
            .where(Exemplaire.user_id == user.id, Exemplaire.skin_id == skin_id)
            .order_by(Exemplaire.id)
        )
    ).all()

    now = datetime.now(UTC)
    since = now - timedelta(days=PERIOD_DAYS[period]) if period in PERIOD_DAYS else None

    async def load(serie: Serie, start: datetime | None) -> list[Point]:
        return (await series_since(session, [skin_id], serie, start))[skin_id]

    cours_all = await load(COURS, None)
    annonce = (await latest_points(session, [skin_id], ANNONCES_SKINPORT)).get(skin_id)
    valuation = value_skin(cours_all[-1] if cours_all else None, annonce, now)
    top = peak(cours_all)

    active = [e for e in mine if e.removed_at is None]
    csfloat = rolling_median(await daily_points(session, skin_id, SerieJour.CSFLOAT), SMOOTHING)
    cours_journalier = await daily_points(session, skin_id, SerieJour.COURS)
    first = cours_all[0] if cours_all else None
    estimates = []
    for e in active:
        if e.purchase_date is None or e.purchase_price_cents is None or first is None:
            continue
        bought_at = datetime.combine(e.purchase_date, time(), tzinfo=UTC)
        if bought_at < first.observed_at:
            estimates.append(
                Estimate(
                    exemplaire_id=e.id,
                    points=[
                        CurvePoint(t=bought_at, v=e.purchase_price_cents),
                        CurvePoint(t=first.observed_at, v=first.price_cents),
                    ],
                )
            )

    return SkinDetail(
        skin_id=skin.id,
        name=skin.market_hash_name,
        icon_url=skin.icon_url,
        suivi=await is_followed(session, user.id, skin_id),
        owned=bool(active),
        unit_value_cents=valuation.price_cents if valuation else None,
        basis=valuation.basis if valuation else None,
        as_of=valuation.as_of if valuation else None,
        stale=valuation.stale if valuation else False,
        stats=SkinStats(
            variation_7d=variation(cours_all, now, 7),
            variation_30d=variation(cours_all, now, 30),
            peak_cents=top.price_cents if top else None,
            peak_at=top.observed_at if top else None,
            drawdown_pct=drawdown_from_peak(cours_all),
            sales_volume_7d=cours_all[-1].volume if cours_all else None,
            tracked_since=first.observed_at if first else None,
        ),
        curves=Curves(
            cours=curve([p for p in cours_all if since is None or p.observed_at >= since]),
            annonces_skinport=curve(await load(ANNONCES_SKINPORT, since)),
            annonces_market_csgo=curve(await load(ANNONCES_MARKET_CSGO, since)),
        ),
        historique=Historique(
            cours_journalier=[
                CurvePoint(t=t, v=v) for t, v in with_gaps(cours_journalier, HISTORY_GAP)
            ],
            csfloat=[CurvePoint(t=t, v=v) for t, v in with_gaps(csfloat, HISTORY_GAP)],
            csfloat_depuis=csfloat[0].observed_at.date() if csfloat else None,
            variation_csfloat_90d=variation(csfloat, now, 90),
            variation_csfloat_365d=variation(csfloat, now, 365),
        ),
        exemplaires=[
            ExemplaireOut(
                id=e.id,
                purchase_price_cents=e.purchase_price_cents,
                purchase_date=e.purchase_date,
                net_gain_cents=(
                    net_gain(
                        valuation.price_cents, e.purchase_price_cents, settings.csfloat_sell_fee_bps
                    )
                    if valuation and e.purchase_price_cents is not None
                    else None
                ),
            )
            for e in active
        ],
        estimates=estimates,
    )
