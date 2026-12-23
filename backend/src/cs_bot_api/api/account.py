import logging
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.api.schemas import Credentials, Me, SteamIdIn, SyncOut
from cs_bot_api.auth import (
    COOKIE_NAME,
    AppSettings,
    CurrentUser,
    DbSession,
    LoginLimiter,
    create_token,
    hash_password,
    verify_password,
)
from cs_bot_api.config import Settings
from cs_bot_api.db import get_sessionmaker
from cs_bot_api.inventory import SyncResult, sync_inventory
from cs_bot_api.models import User
from cs_bot_api.steam import (
    InvalidSteamId,
    InventoryPrivate,
    SteamRateLimited,
    fetch_inventory,
    resolve_steam_id,
)

log = logging.getLogger(__name__)
router = APIRouter()

LOGIN_SYNC_MIN_INTERVAL = timedelta(minutes=10)


def to_me(user: User) -> Me:
    return Me(
        id=user.id,
        email=user.email,
        steam_id=user.steam_id,
        inventory_synced_at=user.inventory_synced_at,
    )


def set_session_cookie(response: Response, user: User, settings: Settings) -> None:
    response.set_cookie(
        COOKIE_NAME,
        create_token(user.id, settings),
        max_age=settings.jwt_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


async def sync_user(session: AsyncSession, user: User, client: httpx.AsyncClient) -> SyncResult:
    """Réimporte l'inventaire Steam. Lève InventoryPrivate ou SteamRateLimited."""
    if user.steam_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "steam_id_manquant")
    items = await fetch_inventory(client, user.steam_id)
    return await sync_inventory(session, user, items, datetime.now(UTC))


async def sync_in_background(user_id: int, client: httpx.AsyncClient) -> None:
    async with get_sessionmaker()() as session:
        user = await session.get(User, user_id)
        if user is None or user.steam_id is None:
            return
        try:
            await sync_user(session, user, client)
        except Exception:
            log.warning("Import d'inventaire en arrière-plan raté pour l'utilisateur %s", user_id)


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: Credentials, response: Response, session: DbSession, settings: AppSettings
) -> Me:
    email = body.email.lower()
    if await session.scalar(select(func.count()).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "email_deja_utilise")
    user = User(email=email, password_hash=hash_password(body.password))
    session.add(user)
    await session.commit()
    set_session_cookie(response, user, settings)
    return to_me(user)


@router.post("/auth/login")
async def login(
    body: Credentials,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    session: DbSession,
    settings: AppSettings,
) -> Me:
    limiter: LoginLimiter = request.app.state.login_limiter
    email = body.email.lower()
    key = (request.client.host if request.client else "?", email)
    now = datetime.now(UTC)
    if limiter.blocked(key, now):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "trop_de_tentatives")
    user = await session.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(body.password, user.password_hash):
        limiter.fail(key, now)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "identifiants_invalides")
    limiter.reset(key)
    set_session_cookie(response, user, settings)
    synced = user.inventory_synced_at
    if user.steam_id and (synced is None or now - synced > LOGIN_SYNC_MIN_INTERVAL):
        background.add_task(sync_in_background, user.id, request.app.state.http)
    return to_me(user)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me")
async def me(user: CurrentUser) -> Me:
    return to_me(user)


class SteamSyncOut(Me):
    sync: SyncOut


@router.put("/me/steam")
async def set_steam_id(
    body: SteamIdIn, request: Request, user: CurrentUser, session: DbSession
) -> SteamSyncOut:
    client: httpx.AsyncClient = request.app.state.http
    try:
        user.steam_id = await resolve_steam_id(client, body.steam)
    except InvalidSteamId as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "steam_id_invalide") from exc
    await session.commit()
    result = await sync_or_raise(session, user, client)
    return SteamSyncOut(**to_me(user).model_dump(), sync=SyncOut(**result.__dict__))


async def sync_or_raise(session: AsyncSession, user: User, client: httpx.AsyncClient) -> SyncResult:
    try:
        return await sync_user(session, user, client)
    except InventoryPrivate as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "inventaire_prive") from exc
    except (SteamRateLimited, httpx.HTTPError) as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "steam_indisponible") from exc
