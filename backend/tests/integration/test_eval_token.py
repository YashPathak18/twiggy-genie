from datetime import time
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import security
from app.core.config import get_settings
from app.db.models import Profile, Restaurant, Token, User

# A made-up city, so the tests do not depend on seeded data.
BODY: dict[str, Any] = {"diet": "veg", "allergens": ["nuts"], "city": "testville", "budget": 500}


@pytest.fixture(autouse=True)
async def city(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        for restaurant_id, lat in (("T001", 10.0), ("T002", 12.0)):
            session.add(
                Restaurant(
                    id=restaurant_id,
                    name="Test Kitchen",
                    city="Testville",
                    cuisine="Test",
                    description="",
                    lat=lat,
                    lng=70.0,
                    rating=Decimal("4.0"),
                    opens_at=time(9),
                    closes_at=time(22),
                    is_open=True,
                    price_band=1,
                )
            )
        await session.commit()


async def test_creates_a_fresh_eval_user_with_the_profile(
    client: AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    first = await client.post("/api/eval/token", json=BODY)
    second = await client.post("/api/eval/token", json=BODY)

    assert first.status_code == second.status_code == 200
    assert set(first.json()) == {"token"}
    token_hash = security.hash_token(first.json()["token"])
    async with sessions() as session:
        stored = (
            await session.execute(select(Token).where(Token.token_hash == token_hash))
        ).scalar_one()
        user = await session.get(User, stored.user_id)
        profile = await session.get(Profile, stored.user_id)
    assert stored.kind == "eval"
    assert user is not None and user.is_eval and user.email is None
    assert profile is not None
    assert (profile.city, profile.lat, profile.lng) == ("Testville", 11.0, 70.0)
    assert (profile.diet, profile.default_budget) == ("veg", 500)
    assert profile.allergens == ["peanut", "tree_nut"]

    headers = {"Authorization": f"Bearer {second.json()['token']}"}
    me = await client.get("/api/auth/me", headers=headers)
    assert me.json()["id"] != str(user.id)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"diet": "vegan"}, "invalid_input"),
        ({"budget": 0}, "invalid_input"),
        ({"address": "221B Baker Street"}, "invalid_input"),
        ({"allergens": ["sesame"]}, "unknown_allergen"),
        ({"city": "Atlantis"}, "unknown_city"),
    ],
)
async def test_bad_profiles_are_rejected(
    client: AsyncClient, change: dict[str, Any], code: str
) -> None:
    response = await client.post("/api/eval/token", json=BODY | change)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


async def test_allergens_are_required(client: AsyncClient) -> None:
    body = {key: value for key, value in BODY.items() if key != "allergens"}

    assert (await client.post("/api/eval/token", json=body)).status_code == 422


async def test_endpoint_is_rate_limited(client: AsyncClient) -> None:
    for _ in range(get_settings().eval_rate_limit_per_minute):
        await client.post("/api/eval/token", json=BODY | {"city": "Atlantis"})

    response = await client.post("/api/eval/token", json=BODY)

    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
