import httpx

from tests.conftest import register


async def test_register_logs_in_and_me_works(client: httpx.AsyncClient) -> None:
    me = await register(client, "Moi@Example.com")

    assert me["email"] == "moi@example.com"
    response = await client.get("/me")
    assert response.status_code == 200
    assert response.json()["steam_id"] is None


async def test_session_cookie_is_http_only(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/auth/register", json={"email": "a@example.com", "password": "motdepasse123"}
    )

    assert "httponly" in response.headers["set-cookie"].lower()


async def test_duplicate_email_is_refused(client: httpx.AsyncClient) -> None:
    await register(client)
    response = await client.post(
        "/auth/register", json={"email": "moi@example.com", "password": "autrechose123"}
    )

    assert response.status_code == 409


async def test_short_password_is_refused(client: httpx.AsyncClient) -> None:
    response = await client.post("/auth/register", json={"email": "a@b.fr", "password": "court"})

    assert response.status_code == 422


async def test_login_logout(client: httpx.AsyncClient) -> None:
    await register(client)
    await client.post("/auth/logout")
    assert (await client.get("/me")).status_code == 401

    response = await client.post(
        "/auth/login", json={"email": "moi@example.com", "password": "motdepasse123"}
    )
    assert response.status_code == 200
    assert (await client.get("/me")).status_code == 200


async def test_repeated_failures_block_login(client: httpx.AsyncClient) -> None:
    await register(client)
    await client.post("/auth/logout")
    for _ in range(5):
        bad = await client.post(
            "/auth/login", json={"email": "moi@example.com", "password": "mauvais-mdp"}
        )
        assert bad.status_code == 401

    response = await client.post(
        "/auth/login", json={"email": "moi@example.com", "password": "motdepasse123"}
    )
    assert response.status_code == 429


async def test_private_routes_need_login(client: httpx.AsyncClient) -> None:
    for path in ("/me", "/inventory", "/dashboard", "/status", "/skins/1"):
        assert (await client.get(path)).status_code == 401, path


async def test_forged_cookie_is_rejected(client: httpx.AsyncClient) -> None:
    client.cookies.set("cs_session", "pas-un-jwt")

    assert (await client.get("/me")).status_code == 401


async def test_reset_password_command(client: httpx.AsyncClient) -> None:
    from cs_bot_api.cli import reset_password

    await register(client)
    await client.post("/auth/logout")

    assert await reset_password("MOI@example.com", "nouveau-mdp-123")
    assert not await reset_password("inconnu@example.com", "nouveau-mdp-123")
    response = await client.post(
        "/auth/login", json={"email": "moi@example.com", "password": "nouveau-mdp-123"}
    )
    assert response.status_code == 200
