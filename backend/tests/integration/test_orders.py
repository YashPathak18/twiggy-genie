"""Preview, place, track and cancel through the REST API, with a made-up city."""

import asyncio
import uuid
from datetime import time, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utc_now
from app.db.models import Confirmation, Dish, Order, Restaurant, User
from app.db.session import get_engine, get_sessionmaker
from app.main import create_app

PROFILE: dict[str, Any] = {
    "diet": "veg",
    "allergens": [],
    "city": "Ordertown",
    "address": "1 Test Road",
    "default_budget": 150,
}


def rows() -> list[Restaurant | Dish]:
    restaurant = Restaurant(
        id="O001",
        name="Order Kitchen",
        city="Ordertown",
        cuisine="Test",
        description="",
        lat=10.0,
        lng=70.0,
        rating=Decimal("4.0"),
        opens_at=time(0),
        closes_at=time(0),
        is_open=True,
        price_band=1,
    )
    dish = Dish(
        id="O0001",
        restaurant_id="O001",
        name="Plain Dosa",
        veg_type="veg",
        jain_friendly=False,
        spice_level=1,
        allergens=[],
        price=100,
        prep_minutes=10,
        rating=Decimal("4.0"),
    )
    return [restaurant, dish]


async def sign_up(client: AsyncClient) -> None:
    body = {"email": f"{uuid.uuid4().hex}@example.com", "password": "correct horse battery"}
    response = await client.post("/api/auth/register", json=body)
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
    assert (await client.put("/api/profile", json=PROFILE)).status_code == 200


async def add(client: AsyncClient, quantity: int) -> None:
    body = {"dish_id": "O0001", "quantity": quantity}
    assert (await client.put("/api/cart/items", json=body)).status_code == 200


async def preview(client: AsyncClient, **body: int) -> str:
    response = await client.post("/api/orders/preview", json=body)
    confirmation_id: str = response.json()["confirmation_id"]
    return confirmation_id


async def place(client: AsyncClient, confirmation_id: str) -> Any:
    return await client.post("/api/orders", json={"confirmation_id": confirmation_id})


def code(response: Any) -> str:
    error_code: str = response.json()["error"]["code"]
    return error_code


@pytest.fixture
async def shop(client: AsyncClient, sessions: async_sessionmaker[AsyncSession]) -> AsyncClient:
    async with sessions() as session:
        restaurant, dish = rows()
        session.add(restaurant)
        await session.flush()
        session.add(dish)
        await session.commit()
    await sign_up(client)
    return client


async def test_preview_then_place_creates_one_order_and_empties_the_cart(
    shop: AsyncClient,
) -> None:
    await add(shop, 2)
    previewed = (await shop.post("/api/orders/preview", json={})).json()
    assert previewed["total"] == 200
    assert previewed["warnings"] == ["This is ₹50 over your usual budget."]

    placed = await place(shop, previewed["confirmation_id"])
    again = await place(shop, previewed["confirmation_id"])

    assert placed.status_code == 201
    assert placed.json()["status"] == "PLACED"
    assert code(again) == "confirmation_used"
    assert (await shop.get("/api/cart")).json()["items"] == []


async def test_cap_empty_cart_and_unknown_id_are_refused(shop: AsyncClient) -> None:
    assert code(await shop.post("/api/orders/preview", json={})) == "empty_cart"
    await add(shop, 2)

    over = await shop.post("/api/orders/preview", json={"max_total": 199})

    assert code(over) == "over_cap"
    assert "confirmation_id" not in over.text
    assert code(await place(shop, "made-up")) == "invalid_confirmation"


@pytest.mark.parametrize("change", ["cart", "address", "expiry", "allergy", "closed"])
async def test_anything_that_changes_voids_the_preview(
    shop: AsyncClient, sessions: async_sessionmaker[AsyncSession], change: str
) -> None:
    await add(shop, 1)
    confirmation_id = await preview(shop)

    if change == "cart":
        await add(shop, 2)
    elif change == "address":
        await shop.put("/api/profile", json=PROFILE | {"address": "2 Other Road"})
    elif change == "allergy":
        await shop.put("/api/profile", json=PROFILE | {"diet": "jain"})
    else:
        statement = (
            update(Confirmation).values(expires_at=utc_now() - timedelta(seconds=1))
            if change == "expiry"
            else update(Restaurant).where(Restaurant.id == "O001").values(is_open=False)
        )
        async with sessions() as session:
            await session.execute(statement)
            await session.commit()

    response = await place(shop, confirmation_id)

    expected = {
        "cart": "cart_changed",
        "address": "cart_changed",
        "expiry": "confirmation_expired",
        "allergy": "diet_blocked",
        "closed": "restaurant_closed",
    }
    assert code(response) == expected[change]


async def test_above_2000_needs_a_second_confirmation(shop: AsyncClient) -> None:
    await add(shop, 21)

    first = await place(shop, await preview(shop))

    assert code(first) == "high_value_confirmation_required"
    second_id = first.json()["error"]["details"]["confirmation_id"]
    assert (await place(shop, second_id)).status_code == 201


async def test_status_moves_with_time_and_cancel_has_a_cut_off(
    shop: AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await add(shop, 1)
    order_id = (await place(shop, await preview(shop))).json()["order_id"]
    async with sessions() as session:
        await session.execute(update(Order).values(created_at=utc_now() - timedelta(hours=2)))
        await session.commit()

    tracked = (await shop.get(f"/api/orders/{order_id}")).json()
    cancelled = await shop.post(f"/api/orders/{order_id}/cancel")

    assert tracked["status"] == "DELIVERED"
    assert len(tracked["timeline"]) == 5
    assert code(cancelled) == "too_late_to_cancel"


async def test_a_fresh_order_can_be_cancelled(shop: AsyncClient) -> None:
    await add(shop, 1)
    order_id = (await place(shop, await preview(shop))).json()["order_id"]

    response = await shop.post(f"/api/orders/{order_id}/cancel")

    assert response.json()["status"] == "CANCELLED"


async def test_another_user_cannot_see_or_use_anything(shop: AsyncClient) -> None:
    await add(shop, 1)
    unused_id = await preview(shop)
    order_id = (await place(shop, await preview(shop))).json()["order_id"]

    await sign_up(shop)

    assert (await shop.get(f"/api/orders/{order_id}")).status_code == 404
    assert (await shop.post(f"/api/orders/{order_id}/cancel")).status_code == 404
    assert code(await place(shop, unused_id)) == "invalid_confirmation"


async def test_parallel_place_calls_create_one_order() -> None:
    """Needs real, separate connections, so it commits and then cleans up."""
    async with get_sessionmaker()() as session, session.begin():
        restaurant, dish = rows()
        session.add(restaurant)
        await session.flush()
        session.add(dish)
    user_id = None
    try:
        transport = ASGITransport(app=create_app())
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await sign_up(client)
            user_id = uuid.UUID((await client.get("/api/auth/me")).json()["id"])
            await add(client, 1)
            confirmation_id = await preview(client)

            responses = await asyncio.gather(*[place(client, confirmation_id) for _ in range(4)])

        assert sorted(r.status_code for r in responses) == [201, 409, 409, 409]
        async with get_sessionmaker()() as session:
            placed = await session.scalars(select(Order).where(Order.user_id == user_id))
            assert len(placed.all()) == 1
    finally:
        async with get_sessionmaker()() as session, session.begin():
            await session.execute(delete(Order).where(Order.user_id == user_id))
            await session.execute(delete(User).where(User.id == user_id))
            await session.execute(delete(Dish).where(Dish.id == "O0001"))
            await session.execute(delete(Restaurant).where(Restaurant.id == "O001"))
        await get_engine().dispose()
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
