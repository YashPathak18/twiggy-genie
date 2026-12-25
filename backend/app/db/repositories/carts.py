"""Every function is scoped to one user. Writes lock the cart row first."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Cart, CartItem, Dish


async def get(session: AsyncSession, user_id: uuid.UUID) -> Cart | None:
    return await session.scalar(select(Cart).where(Cart.user_id == user_id))


async def lock(session: AsyncSession, user_id: uuid.UUID) -> Cart:
    """Create the cart if needed, then lock it so parallel edits run one at a time."""
    await session.execute(
        insert(Cart).values(user_id=user_id).on_conflict_do_nothing(index_elements=["user_id"])
    )
    result = await session.scalars(select(Cart).where(Cart.user_id == user_id).with_for_update())
    return result.one()


async def items(session: AsyncSession, cart_id: uuid.UUID) -> list[tuple[CartItem, Dish]]:
    result = await session.execute(
        select(CartItem, Dish).join(Dish).where(CartItem.cart_id == cart_id).order_by(Dish.id)
    )
    return [(item, dish) for item, dish in result]


async def get_item(session: AsyncSession, cart_id: uuid.UUID, dish_id: str) -> CartItem | None:
    return await session.get(CartItem, (cart_id, dish_id))


async def remove_item(session: AsyncSession, item: CartItem) -> None:
    await session.delete(item)
    await session.flush()


async def clear(session: AsyncSession, cart_id: uuid.UUID) -> None:
    await session.execute(delete(CartItem).where(CartItem.cart_id == cart_id))
