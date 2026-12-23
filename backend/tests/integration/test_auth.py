import asyncio
import uuid
from datetime import timedelta

from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import security
from app.core.clock import utc_now
from app.db.models import Token, User
from app.db.session import get_engine, get_sessionmaker
from app.main import create_app

PASSWORD = "correct horse battery"


def new_email() -> str:
    return f"user-{uuid.uuid4().hex}@example.com"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def register(client: AsyncClient, email: str) -> Response:
    return await client.post("/api/auth/register", json={"email": email, "password": PASSWORD})


async def test_register_stores_only_hashes(
    client: AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    email = new_email()

    response = await register(client, email.upper())

    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    token = response.json()["access_token"]
    async with sessions() as session:
        user = (await session.execute(select(User).where(User.email == email))).scalar_one()
        stored = (await session.execute(select(Token).where(Token.user_id == user.id))).scalar_one()
    assert user.password_hash is not None
    assert user.password_hash.startswith("$argon2id$")
    assert stored.token_hash == security.hash_token(token)
    assert stored.token_hash != token


async def test_duplicate_email_is_rejected_case_insensitively(client: AsyncClient) -> None:
    email = new_email()
    await register(client, email)

    response = await register(client, email.upper())

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


async def test_wrong_password_and_unknown_email_look_identical(client: AsyncClient) -> None:
    email = new_email()
    await register(client, email)

    wrong = await client.post("/api/auth/login", json={"email": email, "password": "nope"})
    unknown = await client.post("/api/auth/login", json={"email": new_email(), "password": "nope"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_logout_revokes_only_the_presented_token(client: AsyncClient) -> None:
    email = new_email()
    first = (await register(client, email)).json()["access_token"]
    login = await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    second = login.json()["access_token"]

    assert (await client.post("/api/auth/logout", headers=bearer(first))).status_code == 204

    assert (await client.get("/api/auth/me", headers=bearer(first))).status_code == 401
    assert (await client.get("/api/auth/me", headers=bearer(second))).status_code == 200


async def test_expired_token_is_rejected(
    client: AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    token = (await register(client, new_email())).json()["access_token"]
    async with sessions() as session:
        await session.execute(
            update(Token)
            .where(Token.token_hash == security.hash_token(token))
            .values(expires_at=utc_now() - timedelta(seconds=1))
        )
        await session.commit()

    response = await client.get("/api/auth/me", headers=bearer(token))

    assert response.status_code == 401


async def test_missing_or_invalid_token_is_rejected(client: AsyncClient) -> None:
    for headers in ({}, bearer("made-up"), {"Authorization": "Basic abc"}):
        response = await client.get("/api/auth/me", headers=headers)

        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


async def test_identity_comes_only_from_the_token(client: AsyncClient) -> None:
    alice = (await register(client, new_email())).json()
    bob = (await register(client, new_email())).json()

    response = await client.get(
        "/api/auth/me",
        params={"user_id": bob["user"]["id"]},
        headers=bearer(alice["access_token"]),
    )

    assert response.json() == alice["user"]


async def test_validation_errors_never_echo_the_password(client: AsyncClient) -> None:
    for body in (
        {"email": new_email(), "password": "short7!"},
        {"password": "secret-without-email"},
        {"email": new_email(), "password": PASSWORD, "user_id": str(uuid.uuid4())},
    ):
        response = await client.post("/api/auth/register", json=body)

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_input"
        assert body["password"] not in response.text


async def test_parallel_registration_creates_one_user() -> None:
    """Needs real, separate connections, so it commits and then cleans up."""
    email = new_email()
    transport = ASGITransport(app=create_app())
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            responses = await asyncio.gather(register(client, email), register(client, email))

        assert sorted(r.status_code for r in responses) == [201, 409]
    finally:
        async with get_sessionmaker()() as session, session.begin():
            await session.execute(delete(User).where(User.email == email))
        await get_engine().dispose()
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
