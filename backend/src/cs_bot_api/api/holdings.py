from datetime import UTC, datetime, timedelta

import httpx
from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from cs_bot_api.api.account import sync_or_raise
from cs_bot_api.api.schemas import (
    ExemplaireOut,
    ExemplairePatch,
    HoldingOut,
    InventoryOut,
    SyncOut,
)
from cs_bot_api.auth import AppSettings, CurrentUser, DbSession
from cs_bot_api.models import Exemplaire
from cs_bot_api.portfolio import Holding, load_holdings, totals
from cs_bot_api.prices import COURS, series_since
from cs_bot_api.valuation import variation

router = APIRouter()

REFRESH_COOLDOWN = timedelta(seconds=60)
# Assez d'historique pour trouver un point juste avant la borne des 7 jours.
VARIATION_LOOKBACK = timedelta(days=10)


def exemplaire_out(holding: Holding, exemplaire: Exemplaire) -> ExemplaireOut:
    return ExemplaireOut(
        id=exemplaire.id,
        purchase_price_cents=exemplaire.purchase_price_cents,
        purchase_date=exemplaire.purchase_date,
        net_gain_cents=holding.exemplaire_gain(exemplaire),
    )


@router.get("/inventory")
async def inventory(user: CurrentUser, session: DbSession, settings: AppSettings) -> InventoryOut:
    now = datetime.now(UTC)
    holdings = await load_holdings(session, user.id, now, settings)
    kept = [h for h in holdings if not h.excluded]
    cours = await series_since(session, (h.skin.id for h in kept), COURS, now - VARIATION_LOOKBACK)
    value, gain = totals(holdings)
    return InventoryOut(
        synced_at=user.inventory_synced_at,
        total_value_cents=value,
        net_gain_cents=gain,
        excluded_count=sum(len(h.exemplaires) for h in holdings if h.excluded),
        skins=[
            HoldingOut(
                skin_id=h.skin.id,
                name=h.skin.market_hash_name,
                icon_url=h.skin.icon_url,
                count=len(h.exemplaires),
                unit_value_cents=h.valuation.price_cents if h.valuation else None,
                basis=h.valuation.basis if h.valuation else None,
                as_of=h.valuation.as_of if h.valuation else None,
                stale=h.valuation.stale if h.valuation else False,
                total_value_cents=h.total_value_cents,
                net_gain_cents=h.net_gain_cents,
                variation_7d=variation(cours[h.skin.id], now, 7),
                exemplaires=[exemplaire_out(h, e) for e in h.exemplaires],
            )
            for h in kept
        ],
    )


@router.post("/inventory/refresh")
async def refresh(request: Request, user: CurrentUser, session: DbSession) -> SyncOut:
    synced = user.inventory_synced_at
    if synced is not None and datetime.now(UTC) - synced < REFRESH_COOLDOWN:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "actualisation_trop_rapprochee")
    client: httpx.AsyncClient = request.app.state.http
    result = await sync_or_raise(session, user, client)
    return SyncOut(**result.__dict__)


@router.patch("/exemplaires/{exemplaire_id}")
async def update_exemplaire(
    exemplaire_id: int,
    body: ExemplairePatch,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
) -> ExemplaireOut:
    exemplaire = await session.scalar(
        select(Exemplaire).where(Exemplaire.id == exemplaire_id, Exemplaire.user_id == user.id)
    )
    if exemplaire is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "exemplaire_introuvable")
    for field in body.model_fields_set:
        setattr(exemplaire, field, getattr(body, field))
    await session.commit()

    holdings = await load_holdings(session, user.id, datetime.now(UTC), settings)
    holding = next((h for h in holdings if h.skin.id == exemplaire.skin_id), None)
    if holding is None:  # exemplaire déjà sorti de l'inventaire
        return ExemplaireOut(
            id=exemplaire.id,
            purchase_price_cents=exemplaire.purchase_price_cents,
            purchase_date=exemplaire.purchase_date,
            net_gain_cents=None,
        )
    return exemplaire_out(holding, exemplaire)
