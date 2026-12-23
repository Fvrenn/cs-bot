import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

import httpx
from fastapi import FastAPI
from sqlalchemy import text

from cs_bot_api.api import account, alertes, holdings, overview, skins, suivis
from cs_bot_api.auth import LoginLimiter
from cs_bot_api.config import get_settings
from cs_bot_api.db import get_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.login_limiter = LoginLimiter(
        settings.login_max_failures, timedelta(minutes=settings.login_lockout_minutes)
    )
    async with httpx.AsyncClient() as client:
        app.state.http = client
        yield


def create_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    app = FastAPI(title="CS2 Skin Tracker", lifespan=lifespan)
    for module in (account, holdings, skins, suivis, alertes, overview):
        app.include_router(module.router)

    @app.get("/health")
    async def health() -> dict[str, bool]:
        async with get_engine().connect() as connection:
            await connection.execute(text("select 1"))
        return {"ok": True}

    return app


app = create_app()
