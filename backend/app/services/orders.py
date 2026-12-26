"""Track and cancel. Every lookup is scoped to the owner."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Order, OrderEvent
from app.db.repositories import orders
from app.domain.order_state import CANCELLABLE
from app.domain.vocabulary import OrderStatus
from app.schemas.order import OrderEventResponse, OrderLine, OrderResponse
from app.simulator.order_status import advance


async def to_response(session: AsyncSession, order: Order) -> OrderResponse:
    items = await orders.items(session, order.id)
    events = await orders.events(session, order.id)
    return OrderResponse(
        order_id=order.id,
        status=OrderStatus(order.status),
        items=[
            OrderLine(dish_id=i.dish_id, name=i.name, unit_price=i.unit_price, quantity=i.quantity)
            for i in items
        ],
        total=order.total,
        address=order.address,
        eta_minutes=order.eta_minutes,
        placed_at=order.created_at,
        timeline=[
            OrderEventResponse(status=OrderStatus(e.status), at=e.created_at) for e in events
        ],
    )


async def _current(session: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID) -> Order:
    order = await orders.lock(session, user_id, order_id)
    if order is None:
        # Another user's order looks exactly like a missing one.
        raise AppError("not_found", "Order not found.", 404)
    advance(session, order, utc_now(), get_settings().simulator_speed)
    await session.flush()
    return order


async def track(session: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID) -> OrderResponse:
    order = await _current(session, user_id, order_id)
    response = await to_response(session, order)
    await session.commit()
    return response


async def cancel(session: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID) -> OrderResponse:
    order = await _current(session, user_id, order_id)
    if order.status != OrderStatus.CANCELLED:
        if OrderStatus(order.status) not in CANCELLABLE:
            await session.commit()
            raise AppError("too_late_to_cancel", "The kitchen has already started.", 409)
        order.status = OrderStatus.CANCELLED.value
        orders.add_event(
            session, OrderEvent(order_id=order.id, status=order.status, created_at=utc_now())
        )
        await session.flush()
    response = await to_response(session, order)
    await session.commit()
    return response
