import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.collector import register_catalogue
from cs_bot_api.discord import (
    MAX_CONTENT,
    LigneMouvement,
    mouvement_content,
    mouvement_line,
    mouvement_messages,
)
from cs_bot_api.models import Exemplaire, Mouvement, Repere, Skin, User
from cs_bot_api.mouvements import check_mouvements
from cs_bot_api.paliers import franchit, pourcentage
from cs_bot_api.prices import COURS
from tests.conftest import add_releve, register, user_by_email

WEBHOOK = "https://discord.com/api/webhooks/123/jeton-secret"
ASIIMOV = "AWP | Asiimov (Field-Tested)"
REDLINE = "AK-47 | Redline (Field-Tested)"
THRESHOLD = 50


@pytest.mark.parametrize(
    ("repere", "prix", "expected"),
    [
        (1000, 1099, False),
        (1000, 1100, True),  # +10 % pile
        (1000, 901, False),
        (1000, 900, True),
        (1000, 1000, False),
        (0, 500, False),
    ],
)
def test_franchit(repere: int, prix: int, expected: bool) -> None:
    assert franchit(repere, prix, 1000) is expected


def test_pourcentage() -> None:
    assert pourcentage(1000, 1100) == 10.0
    assert pourcentage(3000, 2000) == -33.3


def test_mouvement_line() -> None:
    up = LigneMouvement("AK-47 | Redline (Field-Tested)", 2000, 2246, 12.3)
    assert mouvement_line(up) == "📈 **AK-47 | Redline (Field-Tested)** +12,3 % (20,00 € → 22,46 €)"
    down = LigneMouvement("X", 1000, 900, -10.0)
    assert mouvement_line(down).startswith("📉 **X** -10,0 %")


def test_mouvement_messages_stay_under_discord_limit() -> None:
    lignes = [LigneMouvement(f"Skin numéro {i} " + "x" * 60, 1000, 1100, 10.0) for i in range(80)]
    link = "https://skins.example/"
    groups = mouvement_messages(lignes, link)
    assert len(groups) > 1
    assert sorted(i for g in groups for i in g) == list(range(80))
    for group in groups:
        content = mouvement_content([lignes[i] for i in group], link)
        assert len(content) <= MAX_CONTENT
        assert content.endswith(link)


async def setup_user(
    client: httpx.AsyncClient, session: AsyncSession
) -> tuple[User, dict[str, int]]:
    await register(client)
    await register_catalogue(session, {ASIIMOV, REDLINE})
    await session.commit()
    skins = {s.market_hash_name: s.id for s in await session.scalars(select(Skin))}
    user = await user_by_email(session, "moi@example.com")
    user.discord_webhook_url = WEBHOOK
    await session.commit()
    await client.put(f"/suivis/{skins[ASIIMOV]}")
    return user, skins


async def run(session: AsyncSession, now: datetime) -> None:
    async with httpx.AsyncClient() as http:
        await check_mouvements(session, http, now, "https://skins.example", THRESHOLD)


async def test_palier_from_repere_with_grouped_message(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    _, skins = await setup_user(client, session)
    asiimov = skins[ASIIMOV]
    t0 = datetime.now(UTC).replace(microsecond=0)
    sent: list[str] = []

    async def step(cents: int, hours: int) -> None:
        now = t0 + timedelta(hours=hours)
        await add_releve(session, asiimov, COURS, cents, now)
        with respx.mock as mock:
            route = mock.post(WEBHOOK).mock(return_value=httpx.Response(204))
            await run(session, now)
            sent.extend(json.loads(c.request.content)["content"] for c in route.calls)

    await step(1000, 0)  # premier cours : repère posé, pas de message
    assert sent == []
    await step(1090, 1)
    assert sent == []
    await step(1100, 2)
    assert len(sent) == 1
    assert "**AWP | Asiimov (Field-Tested)** +10,0 % (10,00 € → 11,00 €)" in sent[0]
    assert sent[0].endswith("https://skins.example/")
    await step(1050, 3)  # hésite sous le nouveau repère : rien
    await step(1110, 4)
    assert len(sent) == 1
    await step(990, 5)  # -10 % depuis 11,00 €
    assert len(sent) == 2
    assert "-10,0 %" in sent[1]

    mouvements = (await session.scalars(select(Mouvement).order_by(Mouvement.id))).all()
    assert [(m.prix_avant_cents, m.prix_apres_cents) for m in mouvements] == [
        (1000, 1100),
        (1100, 990),
    ]
    assert all(m.notifie_at is not None for m in mouvements)

    dashboard = (await client.get("/dashboard")).json()
    assert [(m["variation"], m["notifie"]) for m in dashboard["derniers_mouvements"]] == [
        (-10.0, True),
        (10.0, True),
    ]


async def test_one_message_for_several_skins_biggest_first(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    user, skins = await setup_user(client, session)
    await client.put(f"/suivis/{skins[REDLINE]}")
    t0 = datetime.now(UTC)
    for skin, cents in ((ASIIMOV, 1000), (REDLINE, 2000)):
        await add_releve(session, skins[skin], COURS, cents, t0)
    await run(session, t0)
    t1 = t0 + timedelta(hours=1)
    for skin, cents in ((ASIIMOV, 1150), (REDLINE, 1500)):
        await add_releve(session, skins[skin], COURS, cents, t1)
    with respx.mock as mock:
        route = mock.post(WEBHOOK).mock(return_value=httpx.Response(204))
        await run(session, t1)
        assert route.call_count == 1
        lines = json.loads(route.calls[0].request.content)["content"].splitlines()
    assert REDLINE in lines[1]  # -25 % avant +15 %
    assert ASIIMOV in lines[2]


async def test_no_mouvement_on_stale_cheap_or_disabled(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    user, skins = await setup_user(client, session)
    asiimov = skins[ASIIMOV]
    t0 = datetime.now(UTC)
    await add_releve(session, asiimov, COURS, 1000, t0)
    await run(session, t0)

    # Cours vieux de 4 h : rien.
    await add_releve(session, asiimov, COURS, 2000, t0 + timedelta(hours=1))
    await run(session, t0 + timedelta(hours=5))
    # Sous le seuil d'exclusion : rien.
    await add_releve(session, asiimov, COURS, 40, t0 + timedelta(hours=6))
    await run(session, t0 + timedelta(hours=6))
    # Mouvements coupés : rien.
    response = await client.put("/me/palier", json={"palier_pct": None})
    assert response.json()["palier_pct"] is None
    await session.refresh(user)
    await add_releve(session, asiimov, COURS, 2000, t0 + timedelta(hours=7))
    await run(session, t0 + timedelta(hours=7))
    assert (await session.scalars(select(Mouvement))).all() == []

    # Palier remis à 50 % : +100 % depuis le repère de 10,00 €.
    assert (await client.put("/me/palier", json={"palier_pct": 50})).json()["palier_pct"] == 50
    assert (await client.put("/me/palier", json={"palier_pct": 0.5})).status_code == 422
    await session.refresh(user)
    with respx.mock as mock:
        mock.post(WEBHOOK).mock(return_value=httpx.Response(204))
        await run(session, t0 + timedelta(hours=7))
    assert len((await session.scalars(select(Mouvement))).all()) == 1


async def test_failed_message_is_retried_then_repere_dropped_when_unfollowed(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    _, skins = await setup_user(client, session)
    asiimov = skins[ASIIMOV]
    t0 = datetime.now(UTC)
    await add_releve(session, asiimov, COURS, 1000, t0)
    await run(session, t0)
    await add_releve(session, asiimov, COURS, 1200, t0 + timedelta(hours=1))
    with respx.mock as mock:
        mock.post(WEBHOOK).mock(return_value=httpx.Response(500))
        await run(session, t0 + timedelta(hours=1))
    mouvement = await session.scalar(select(Mouvement))
    assert mouvement is not None and mouvement.notifie_at is None

    with respx.mock as mock:
        route = mock.post(WEBHOOK).mock(return_value=httpx.Response(204))
        await run(session, t0 + timedelta(hours=2))
        assert route.call_count == 1
    await session.refresh(mouvement)
    assert mouvement.notifie_at is not None

    await client.delete(f"/suivis/{asiimov}")
    await run(session, t0 + timedelta(hours=3))
    assert (await session.scalars(select(Repere))).all() == []


async def test_inventory_variations_explain_the_total(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    user, skins = await setup_user(client, session)
    now = datetime.now(UTC)
    for skin, count in ((REDLINE, 3), (ASIIMOV, 1)):
        for i in range(count):
            session.add(
                Exemplaire(
                    user_id=user.id,
                    skin_id=skins[skin],
                    steam_asset_id=f"{skin}-{i}",
                    first_seen_at=now - timedelta(days=40),
                )
            )
    await session.commit()
    await add_releve(session, skins[REDLINE], COURS, 2000, now - timedelta(days=1, hours=1))
    await add_releve(session, skins[REDLINE], COURS, 2500, now - timedelta(minutes=5))
    await add_releve(session, skins[ASIIMOV], COURS, 1000, now - timedelta(days=1, hours=1))
    await add_releve(session, skins[ASIIMOV], COURS, 800, now - timedelta(minutes=5))

    data = (await client.get("/dashboard/variations", params={"periode": "24h"})).json()
    assert data["contribution_totale_cents"] == 3 * 500 - 200
    assert [(v["name"], v["variation"], v["contribution_cents"]) for v in data["hausses"]] == [
        (REDLINE, 25.0, 1500)
    ]
    assert [(v["name"], v["contribution_cents"]) for v in data["baisses"]] == [(ASIIMOV, -200)]

    week = (await client.get("/dashboard/variations", params={"periode": "7d"})).json()
    assert week["hausses"] == [] and week["sans_historique"] == 2
    assert (await client.get("/dashboard/variations", params={"periode": "1y"})).status_code == 422
