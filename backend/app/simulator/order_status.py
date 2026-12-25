"""Derive an order's status from elapsed time, and record each step once.

There is no background worker: the status catches up whenever the order is read.
"""

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, OrderEvent
from app.db.repositories import orders
from app.domain.order_state import SEQUENCE, schedule
from app.domain.vocabulary import OrderStatus


def advance(session: AsyncSession, order: Order, now: datetime, speed: float) -> None:
    """The caller must hold the order's row lock."""
    if order.status == OrderStatus.CANCELLED:
        return
    reached = SEQUENCE.index(OrderStatus(order.status))
    for status, minute in schedule(order.eta_minutes)[reached + 1 :]:
        due = order.created_at + timedelta(minutes=minute / speed)
        if due > now:
            break
        order.status = status.value
        orders.add_event(
            session, OrderEvent(order_id=order.id, status=status.value, created_at=due)
        )
