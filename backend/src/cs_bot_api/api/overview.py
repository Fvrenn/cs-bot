from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import case, func, select

from cs_bot_api.api.alertes import alertes_out, load_alertes
from cs_bot_api.api.holdings import VARIATION_LOOKBACK
from cs_bot_api.api.schemas import Dashboard, Mover, SnapshotOut, SourceStatus, Status
from cs_bot_api.auth import AppSettings, CurrentUser, DbSession
from cs_bot_api.collector import tracked_skins
from cs_bot_api.models import Alerte, CollectionRun, PortfolioSnapshot, Releve, Source
from cs_bot_api.portfolio import load_holdings, totals
from cs_bot_api.prices import COURS, series_since
from cs_bot_api.valuation import variation

router = APIRouter()

MOVERS = 5


@router.get("/dashboard")
async def dashboard(user: CurrentUser, session: DbSession, settings: AppSettings) -> Dashboard:
    now = datetime.now(UTC)
    holdings = [h for h in await load_holdings(session, user.id, now, settings) if not h.excluded]
    since = now - VARIATION_LOOKBACK
    cours = await series_since(session, (h.skin.id for h in holdings), COURS, since)
    movers = []
    for h in holdings:
        change = variation(cours[h.skin.id], now, 7)
        if change is not None and h.valuation is not None:
            movers.append(
                Mover(
                    skin_id=h.skin.id,
                    name=h.skin.market_hash_name,
                    icon_url=h.skin.icon_url,
                    unit_value_cents=h.valuation.price_cents,
                    variation_7d=change,
                )
            )
    movers.sort(key=lambda m: m.variation_7d, reverse=True)

    snapshots = await session.scalars(
        select(PortfolioSnapshot)
        .where(PortfolioSnapshot.user_id == user.id)
        .order_by(PortfolioSnapshot.day)
    )
    value, gain = totals(holdings)
    return Dashboard(
        total_value_cents=value,
        net_gain_cents=gain,
        history=[
            SnapshotOut(day=s.day, value_cents=s.value_cents, net_gain_cents=s.net_gain_cents)
            for s in snapshots
        ],
        gainers=[m for m in movers if m.variation_7d > 0][:MOVERS],
        losers=[m for m in reversed(movers) if m.variation_7d < 0][:MOVERS],
        alertes_declenchees=await alertes_out(
            session, await load_alertes(session, user.id, Alerte.declenchee_at.is_not(None))
        ),
    )


@router.get("/status")
async def collection_status(_: CurrentUser, session: DbSession) -> Status:
    since = datetime.now(UTC) - timedelta(hours=24)
    sources = []
    for source in Source:
        last = await session.scalar(
            select(CollectionRun)
            .where(CollectionRun.source == source)
            .order_by(CollectionRun.started_at.desc())
            .limit(1)
        )
        last_success = await session.scalar(
            select(func.max(CollectionRun.started_at)).where(
                CollectionRun.source == source, CollectionRun.ok.is_(True)
            )
        )
        points_24h, errors_24h = (
            await session.execute(
                select(
                    func.coalesce(func.sum(CollectionRun.points), 0),
                    func.coalesce(func.sum(case((CollectionRun.ok.is_(False), 1), else_=0)), 0),
                ).where(CollectionRun.source == source, CollectionRun.started_at >= since)
            )
        ).one()
        total = await session.scalar(select(func.count()).where(Releve.source == source))
        sources.append(
            SourceStatus(
                source=source,
                last_run_at=last.started_at if last else None,
                last_run_ok=last.ok if last else None,
                last_error=last.error if last else None,
                last_success_at=last_success,
                points_24h=points_24h,
                errors_24h=errors_24h,
                total_points=total or 0,
            )
        )
    return Status(tracked_skins=len(await tracked_skins(session)), sources=sources)
