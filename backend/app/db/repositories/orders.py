import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, OrderEvent, OrderItem


async def add(session: AsyncSession, order: Order) -> None:
    session.add(order)
    await session.flush()


def add_item(session: AsyncSession, item: OrderItem) -> None:
    session.add(item)


def add_event(session: AsyncSession, event: OrderEvent) -> None:
    session.add(event)


async def lock(session: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID) -> Order | None:
    """Scoped to the owner. Locked, so a status update and a cancel cannot collide."""
    result = await session.scalars(
        select(Order).where(Order.id == order_id, Order.user_id == user_id).with_for_update()
    )
    return result.one_or_none()


async def items(session: AsyncSession, order_id: uuid.UUID) -> list[OrderItem]:
    result = await session.scalars(
        select(OrderItem).where(OrderItem.order_id == order_id).order_by(OrderItem.dish_id)
    )
    return list(result)


async def events(session: AsyncSession, order_id: uuid.UUID) -> list[OrderEvent]:
    result = await session.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order_id).order_by(OrderEvent.id)
    )
    return list(result)
