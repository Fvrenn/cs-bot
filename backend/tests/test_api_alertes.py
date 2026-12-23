import json
from datetime import UTC, datetime, timedelta

import httpx
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.alerting import check_alerts
from cs_bot_api.collector import register_catalogue, tracked_skins
from cs_bot_api.inventory import sync_inventory
from cs_bot_api.models import Alerte, Skin, User
from cs_bot_api.prices import ANNONCES_SKINPORT, COURS
from cs_bot_api.steam import InventoryItem
from tests.conftest import add_releve, register, user_by_email

WEBHOOK = "https://discord.com/api/webhooks/123/jeton-secret"
REDLINE = "AK-47 | Redline (Field-Tested)"
ASIIMOV = "AWP | Asiimov (Field-Tested)"


async def skin_ids(session: AsyncSession) -> dict[str, int]:
    return {s.market_hash_name: s.id for s in await session.scalars(select(Skin))}


async def catalogue(session: AsyncSession) -> dict[str, int]:
    await register_catalogue(session, {REDLINE, ASIIMOV, "AWP | Asiimov (Battle-Scarred)"})
    await session.commit()
    return await skin_ids(session)


async def test_search_follow_and_open_a_skin_not_owned(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await register(client)
    skins = await catalogue(session)
    asiimov = skins[ASIIMOV]

    found = (await client.get("/catalogue", params={"q": "asiimov field"})).json()
    assert [s["name"] for s in found] == [ASIIMOV]
    assert (await client.get("/catalogue", params={"q": "%"})).status_code == 422  # trop court
    assert (await client.get("/catalogue", params={"q": "100%"})).json() == []

    assert (await client.get(f"/skins/{asiimov}")).status_code == 404
    assert (await client.put(f"/suivis/{asiimov}")).status_code == 204
    assert (await client.put(f"/suivis/{asiimov}")).status_code == 204  # idempotent
    assert ASIIMOV in await tracked_skins(session)

    await add_releve(session, asiimov, COURS, 4200, datetime.now(UTC) - timedelta(minutes=5))
    suivis = (await client.get("/suivis")).json()
    assert [(s["name"], s["unit_value_cents"], s["owned"]) for s in suivis] == [
        (ASIIMOV, 4200, False)
    ]
    detail = (await client.get(f"/skins/{asiimov}")).json()
    assert detail["suivi"] is True
    assert detail["exemplaires"] == []

    assert (await client.delete(f"/suivis/{asiimov}")).status_code == 204
    assert (await client.get("/suivis")).json() == []
    assert (await client.get(f"/skins/{asiimov}")).status_code == 404
    assert (await client.put("/suivis/999999")).status_code == 404


async def test_alert_lifecycle_and_isolation(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await register(client, "autre@example.com")
    skins = await catalogue(session)
    asiimov = skins[ASIIMOV]
    await client.put(f"/suivis/{asiimov}")
    body = {"skin_id": asiimov, "sens": "au_dessus", "seuil_cents": 5000}
    created = (await client.post("/alertes", json=body)).json()
    assert created["serie"] == "cours"
    assert created["declenchee_at"] is None

    await client.post("/auth/logout")
    await register(client)
    # Un autre utilisateur ne voit ni ne touche l'alerte, et ne peut pas en poser
    # sur un skin qu'il ne possède ni ne suit.
    assert (await client.get("/alertes")).json() == []
    assert (await client.delete(f"/alertes/{created['id']}")).status_code == 404
    assert (await client.post(f"/alertes/{created['id']}/rearmer")).status_code == 404
    assert (await client.post("/alertes", json=body)).status_code == 404
    assert (await client.get(f"/skins/{asiimov}")).status_code == 404

    await client.put(f"/suivis/{asiimov}")
    mine = (await client.post("/alertes", json={**body, "sens": "en_dessous"})).json()
    bad = {**body, "seuil_cents": 0}
    assert (await client.post("/alertes", json=bad)).status_code == 422
    assert [a["id"] for a in (await client.get("/alertes")).json()] == [mine["id"]]
    assert (await client.delete(f"/alertes/{mine['id']}")).status_code == 204
    assert (await client.get("/alertes")).json() == []


async def test_owned_skin_accepts_an_alert(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await register(client)
    user = await user_by_email(session, "moi@example.com")
    item = InventoryItem(asset_id="1", market_hash_name=REDLINE, icon_url="")
    await sync_inventory(session, user, [item], datetime.now(UTC))
    redline = (await skin_ids(session))[REDLINE]
    await add_releve(session, redline, ANNONCES_SKINPORT, 1900, datetime.now(UTC))
    body = {"skin_id": redline, "sens": "au_dessus", "serie": "annonce_skinport", "seuil_cents": 1}
    created = (await client.post("/alertes", json=body)).json()
    assert created["prix_actuel_cents"] == 1900


async def test_webhook_is_tested_saved_and_never_returned(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await register(client)
    invalid = await client.put("/me/discord", json={"url": "https://evil.example/api/webhooks/1/x"})
    assert invalid.status_code == 422
    assert invalid.json()["detail"] == "webhook_invalide"

    with respx.mock as mock:
        deleted = mock.post(WEBHOOK).mock(return_value=httpx.Response(404))
        response = await client.put("/me/discord", json={"url": WEBHOOK})
        assert response.status_code == 422 and deleted.called

    with respx.mock as mock:
        route = mock.post(WEBHOOK).mock(return_value=httpx.Response(204))
        response = await client.put("/me/discord", json={"url": WEBHOOK})
        assert response.status_code == 200
        assert response.json()["discord_configured"] is True
        assert "jeton-secret" not in response.text
        assert "Webhook relié" in json.loads(route.calls[0].request.content)["content"]

        assert (await client.post("/me/discord/test")).status_code == 204
        assert route.call_count == 2

    assert "jeton-secret" not in (await client.get("/me")).text
    assert (await client.delete("/me/discord")).json()["discord_configured"] is False
    assert (await client.post("/me/discord/test")).status_code == 409


async def setup_alert(
    session: AsyncSession, sens: str = "au_dessus", seuil: int = 5000
) -> tuple[Alerte, int]:
    skins = await catalogue(session)
    user = User(email="a@example.com", password_hash="x", discord_webhook_url=WEBHOOK)
    session.add(user)
    await session.commit()
    alerte = Alerte(
        user_id=user.id, skin_id=skins[ASIIMOV], sens=sens, serie="cours", seuil_cents=seuil
    )
    session.add(alerte)
    await session.commit()
    return alerte, skins[ASIIMOV]


async def run_check(session: AsyncSession, now: datetime, discord_status: int = 204) -> int:
    """Contrôle les alertes avec Discord simulé. Renvoie le nombre de messages envoyés."""
    with respx.mock as mock:
        route = mock.post(WEBHOOK).mock(return_value=httpx.Response(discord_status))
        async with httpx.AsyncClient() as client:
            await check_alerts(session, client, now, "https://skins.example")
        return route.call_count


async def test_alert_fires_once_then_rearms(session: AsyncSession) -> None:
    alerte, asiimov = await setup_alert(session)
    t0 = datetime(2026, 12, 24, 10, 7, tzinfo=UTC)

    await add_releve(session, asiimov, COURS, 4900, t0)
    assert await run_check(session, t0) == 0

    t1 = t0 + timedelta(hours=1)
    await add_releve(session, asiimov, COURS, 5100, t1)
    with respx.mock as mock:
        route = mock.post(WEBHOOK).mock(return_value=httpx.Response(204))
        async with httpx.AsyncClient() as client:
            await check_alerts(session, client, t1, "https://skins.example")
    content = json.loads(route.calls[0].request.content)["content"]
    assert "AWP | Asiimov (Field-Tested)" in content and "51,00 €" in content
    assert f"https://skins.example/skins/{asiimov}" in content
    await session.refresh(alerte)
    assert alerte.declenchee_at == t1 and alerte.notifiee_at == t1

    # Toujours au-dessus : pas de nouveau message.
    t2 = t1 + timedelta(hours=1)
    await add_releve(session, asiimov, COURS, 5300, t2)
    assert await run_check(session, t2) == 0

    # Redescendu de plus de 5 % sous le seuil : réarmée sans message, puis déclenchée à nouveau.
    t3 = t2 + timedelta(hours=1)
    await add_releve(session, asiimov, COURS, 4700, t3)
    assert await run_check(session, t3) == 0
    await session.refresh(alerte)
    assert alerte.declenchee_at is None
    t4 = t3 + timedelta(hours=1)
    await add_releve(session, asiimov, COURS, 5000, t4)
    assert await run_check(session, t4) == 1


async def test_stale_price_never_fires(session: AsyncSession) -> None:
    alerte, asiimov = await setup_alert(session)
    now = datetime(2026, 12, 24, 10, 7, tzinfo=UTC)
    await add_releve(session, asiimov, COURS, 9999, now - timedelta(hours=4))
    assert await run_check(session, now) == 0
    await session.refresh(alerte)
    assert alerte.declenchee_at is None


async def test_failed_message_is_retried_for_24_hours(session: AsyncSession) -> None:
    alerte, asiimov = await setup_alert(session, sens="en_dessous", seuil=1000)
    t0 = datetime(2026, 12, 24, 10, 7, tzinfo=UTC)
    await add_releve(session, asiimov, COURS, 900, t0)
    assert await run_check(session, t0, discord_status=500) == 1
    await session.refresh(alerte)
    assert alerte.declenchee_at == t0 and alerte.notifiee_at is None

    t1 = t0 + timedelta(hours=1)
    await add_releve(session, asiimov, COURS, 900, t1)
    assert await run_check(session, t1) == 1
    await session.refresh(alerte)
    assert alerte.notifiee_at == t1
    assert await run_check(session, t1 + timedelta(minutes=5)) == 0

    # Après 24 h sans succès, on n'insiste plus.
    alerte.notifiee_at = None
    await session.commit()
    later = t0 + timedelta(hours=25)
    await add_releve(session, asiimov, COURS, 900, later)
    assert await run_check(session, later) == 0


async def test_dashboard_lists_triggered_alerts(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await register(client)
    skins = await catalogue(session)
    asiimov = skins[ASIIMOV]
    await client.put(f"/suivis/{asiimov}")
    body = {"skin_id": asiimov, "sens": "au_dessus", "seuil_cents": 100}
    created = (await client.post("/alertes", json=body)).json()
    assert (await client.get("/dashboard")).json()["alertes_declenchees"] == []

    now = datetime.now(UTC)
    await add_releve(session, asiimov, COURS, 4200, now)
    await run_check(session, now)  # pas de webhook : déclenchée, sans message
    triggered = (await client.get("/dashboard")).json()["alertes_declenchees"]
    assert [(a["id"], a["prix_declenchement_cents"], a["notifiee"]) for a in triggered] == [
        (created["id"], 4200, False)
    ]

    rearmed = (await client.post(f"/alertes/{created['id']}/rearmer")).json()
    assert rearmed["declenchee_at"] is None
    assert (await client.get("/dashboard")).json()["alertes_declenchees"] == []
