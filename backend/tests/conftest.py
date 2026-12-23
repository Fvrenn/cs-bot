import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres@localhost:5432/cs_bot_test")
os.environ.setdefault("JWT_SECRET", "secret-de-test-uniquement-assez-long-pour-hs256")

from collections.abc import AsyncIterator  # noqa: E402
from datetime import UTC, datetime  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from cs_bot_api.db import get_engine, get_sessionmaker  # noqa: E402
from cs_bot_api.main import app  # noqa: E402
from cs_bot_api.models import Base, Releve, User  # noqa: E402
from cs_bot_api.prices import Serie  # noqa: E402

assert "test" in os.environ["DATABASE_URL"], "Les tests vident la base : jamais sur la vraie."


@pytest.fixture(scope="session", autouse=True)
async def schema() -> AsyncIterator[None]:
    async with get_engine().begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield
    await get_engine().dispose()


@pytest.fixture(autouse=True)
async def clean_tables() -> AsyncIterator[None]:
    yield
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with get_engine().begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as s:
        yield s


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


async def register(client: httpx.AsyncClient, email: str = "moi@example.com") -> dict[str, object]:
    response = await client.post(
        "/auth/register", json={"email": email, "password": "motdepasse123"}
    )
    assert response.status_code == 201, response.text
    data: dict[str, object] = response.json()
    return data


async def add_releve(
    session: AsyncSession,
    skin_id: int,
    serie: Serie,
    cents: int,
    at: datetime,
    volume: int | None = 10,
) -> None:
    source, type_prix, fenetre = serie
    session.add(
        Releve(
            skin_id=skin_id,
            source=source,
            type_prix=type_prix,
            fenetre=fenetre,
            price_cents=cents,
            volume=volume,
            currency="EUR",
            observed_at=at,
        )
    )
    await session.commit()


async def user_by_email(session: AsyncSession, email: str) -> User:
    from sqlalchemy import select

    user = await session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


def utcnow() -> datetime:
    return datetime.now(UTC)
