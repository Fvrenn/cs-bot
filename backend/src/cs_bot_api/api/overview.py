from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import case, func, select
from sqlalchemy.orm import selectinload

from cs_bot_api.api.alertes import alertes_out, load_alertes
from cs_bot_api.api.schemas import (
    PERIODE_DAYS,
    Dashboard,
    MouvementOut,
    Periode,
    SnapshotOut,
    SourceStatus,
    Status,
    VariationsInventaire,
    VariationSkin,
)
from cs_bot_api.auth import AppSettings, CurrentUser, DbSession
from cs_bot_api.collector import tracked_skins
from cs_bot_api.models import (
    Alerte,
    CollectionRun,
    Mouvement,
    PortfolioSnapshot,
    Releve,
    Source,
)
from cs_bot_api.paliers import pourcentage
from cs_bot_api.portfolio import load_holdings, totals
from cs_bot_api.prices import COURS, series_since
from cs_bot_api.valuation import change_since

router = APIRouter()

DERNIERS_MOUVEMENTS = 15
VARIATIONS = 10
REFERENCE_MARGIN_DAYS = 3


@router.get("/dashboard")
async def dashboard(user: CurrentUser, session: DbSession, settings: AppSettings) -> Dashboard:
    now = datetime.now(UTC)
    holdings = await load_holdings(session, user.id, now, settings)
    snapshots = await session.scalars(
        select(PortfolioSnapshot)
        .where(PortfolioSnapshot.user_id == user.id)
        .order_by(PortfolioSnapshot.day)
    )
    mouvements = await session.scalars(
        select(Mouvement)
        .options(selectinload(Mouvement.skin))
        .where(Mouvement.user_id == user.id)
        .order_by(Mouvement.created_at.desc(), Mouvement.id.desc())
        .limit(DERNIERS_MOUVEMENTS)
    )
    value, gain = totals(holdings)
    return Dashboard(
        total_value_cents=value,
        net_gain_cents=gain,
        history=[
            SnapshotOut(day=s.day, value_cents=s.value_cents, net_gain_cents=s.net_gain_cents)
            for s in snapshots
        ],
        derniers_mouvements=[
            MouvementOut(
                id=m.id,
                skin_id=m.skin_id,
                name=m.skin.market_hash_name,
                icon_url=m.skin.icon_url,
                prix_avant_cents=m.prix_avant_cents,
                prix_apres_cents=m.prix_apres_cents,
                variation=pourcentage(m.prix_avant_cents, m.prix_apres_cents),
                created_at=m.created_at,
                notifie=m.notifie_at is not None,
            )
            for m in mouvements
        ],
        alertes_declenchees=await alertes_out(
            session, await load_alertes(session, user.id, Alerte.declenchee_at.is_not(None))
        ),
    )


@router.get("/dashboard/variations")
async def inventory_variations(
    user: CurrentUser, session: DbSession, settings: AppSettings, periode: Periode = "24h"
) -> VariationsInventaire:
    """Ce que chaque skin de l'inventaire a fait sur la période, sur le cours."""
    now = datetime.now(UTC)
    days = PERIODE_DAYS[periode]
    holdings = [h for h in await load_holdings(session, user.id, now, settings) if not h.excluded]
    # Le point de référence est le dernier d'il y a `days` jours ou plus : de la marge
    # pour retrouver un point même après une panne du worker.
    cours = await series_since(
        session,
        (h.skin.id for h in holdings),
        COURS,
        now - timedelta(days=days + REFERENCE_MARGIN_DAYS),
    )
    variations: list[VariationSkin] = []
    sans_historique = 0
    for h in holdings:
        change = change_since(cours[h.skin.id], now, days)
        if change is None:
            sans_historique += 1
            continue
        before, last = change
        variations.append(
            VariationSkin(
                skin_id=h.skin.id,
                name=h.skin.market_hash_name,
                icon_url=h.skin.icon_url,
                count=len(h.exemplaires),
                prix_cents=last.price_cents,
                prix_reference_cents=before.price_cents,
                variation=pourcentage(before.price_cents, last.price_cents),
                contribution_cents=(last.price_cents - before.price_cents) * len(h.exemplaires),
            )
        )
    variations.sort(key=lambda v: (v.contribution_cents, v.variation))
    return VariationsInventaire(
        periode=periode,
        contribution_totale_cents=sum(v.contribution_cents for v in variations),
        hausses=[v for v in reversed(variations) if v.contribution_cents > 0][:VARIATIONS],
        baisses=[v for v in variations if v.contribution_cents < 0][:VARIATIONS],
        sans_historique=sans_historique,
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
