"""Preview and place. A preview is a single-use, short-lived record bound to the cart."""

import hashlib
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import (
    Cart,
    Confirmation,
    Dish,
    Order,
    OrderEvent,
    OrderItem,
    Profile,
    Restaurant,
)
from app.db.repositories import carts, confirmations, orders, restaurants
from app.domain.budget import cap_violation, needs_second_confirmation, over_budget_by
from app.domain.restrictions import Restrictions
from app.domain.vocabulary import OrderStatus
from app.schemas.order import OrderLine, OrderResponse, PreviewResponse
from app.services.catalog import closed_problem, delivery_eta
from app.services.orders import to_response
from app.services.profile import require_profile


@dataclass(frozen=True)
class CheckedCart:
    """A locked cart whose every item has just passed every rule."""

    cart: Cart
    profile: Profile
    restaurant: Restaurant
    lines: list[tuple[Dish, int]]

    @property
    def total(self) -> int:
        return sum(dish.price * quantity for dish, quantity in self.lines)

    @property
    def eta_minutes(self) -> int:
        prep = max(dish.prep_minutes for dish, _ in self.lines)
        return delivery_eta(self.profile, self.restaurant, prep)

    def fingerprint(self) -> str:
        facts = [
            self.restaurant.id,
            self.profile.city,
            self.profile.address,
            [[dish.id, quantity, dish.price] for dish, quantity in self.lines],
        ]
        return hashlib.sha256(json.dumps(facts).encode()).hexdigest()


async def _check_cart(session: AsyncSession, user_id: uuid.UUID) -> CheckedCart:
    profile = await require_profile(session, user_id)
    cart = await carts.lock(session, user_id)
    rows = await carts.items(session, cart.id)
    restaurant = None
    if rows and cart.restaurant_id:
        restaurant = await restaurants.get(session, cart.restaurant_id)
    if restaurant is None:
        raise AppError("empty_cart", "Your cart is empty.", 409)
    if restaurant.city != profile.city:
        raise AppError("not_deliverable", "This restaurant does not deliver to your city.", 409)
    violations = [closed] if (closed := closed_problem(restaurant)) else []
    restrictions = Restrictions.parse(profile.diet, profile.allergens)
    for _, dish in rows:
        violations.extend(restrictions.violations(dish))
    if violations:
        raise AppError(violations[0].rule.value, violations[0].message, 409)
    return CheckedCart(cart, profile, restaurant, [(dish, item.quantity) for item, dish in rows])


def _new_confirmation(
    session: AsyncSession, checked: CheckedCart, now: datetime, acknowledged: bool
) -> Confirmation:
    confirmation = Confirmation(
        id=secrets.token_urlsafe(32),
        user_id=checked.cart.user_id,
        cart_version=checked.cart.version,
        snapshot_hash=checked.fingerprint(),
        total=checked.total,
        high_value_acknowledged=acknowledged,
        expires_at=now + timedelta(seconds=get_settings().confirmation_ttl_seconds),
    )
    confirmations.add(session, confirmation)
    return confirmation


async def preview(
    session: AsyncSession, user_id: uuid.UUID, max_total: int | None
) -> PreviewResponse:
    checked = await _check_cart(session, user_id)
    total = checked.total
    if violation := cap_violation(total, max_total):
        raise AppError(violation.rule.value, violation.message, 409)

    warnings = []
    if excess := over_budget_by(total, checked.profile.default_budget):
        warnings.append(f"This is ₹{excess} over your usual budget.")
    if needs_second_confirmation(total):
        warnings.append("This is a large order and will need to be confirmed twice.")

    confirmation = _new_confirmation(session, checked, utc_now(), acknowledged=False)
    response = PreviewResponse(
        confirmation_id=confirmation.id,
        expires_at=confirmation.expires_at,
        restaurant_name=checked.restaurant.name,
        items=[
            OrderLine(dish_id=d.id, name=d.name, unit_price=d.price, quantity=q)
            for d, q in checked.lines
        ],
        total=total,
        address=checked.profile.address,
        eta_minutes=checked.eta_minutes,
        warnings=warnings,
    )
    await session.commit()
    return response


async def place(session: AsyncSession, user_id: uuid.UUID, confirmation_id: str) -> OrderResponse:
    # The cart is locked first, so two calls with one id run one after the other.
    cart = await carts.lock(session, user_id)
    confirmation = await confirmations.lock(session, user_id, confirmation_id)
    now = utc_now()
    if confirmation is None:
        raise AppError("invalid_confirmation", "Unknown confirmation id. Preview again.", 404)
    if confirmation.consumed_at is not None:
        raise AppError("confirmation_used", "This confirmation was already used.", 409)
    if confirmation.expires_at <= now:
        raise AppError("confirmation_expired", "This confirmation expired. Preview again.", 409)
    changed = AppError("cart_changed", "Your order changed. Preview again.", 409)
    if confirmation.cart_version != cart.version:
        raise changed
    checked = await _check_cart(session, user_id)
    if confirmation.snapshot_hash != checked.fingerprint():
        raise changed

    confirmation.consumed_at = now
    if needs_second_confirmation(checked.total) and not confirmation.high_value_acknowledged:
        second = _new_confirmation(session, checked, now, acknowledged=True)
        details = {"confirmation_id": second.id, "total": checked.total}
        await session.commit()
        raise AppError(
            "high_value_confirmation_required",
            f"This order is ₹{checked.total}. Ask the user again, then use the new id.",
            409,
            details,
        )

    order = Order(
        user_id=user_id,
        restaurant_id=checked.restaurant.id,
        confirmation_id=confirmation.id,
        status=OrderStatus.PLACED.value,
        total=checked.total,
        address=checked.profile.address,
        eta_minutes=checked.eta_minutes,
        created_at=now,
    )
    await orders.add(session, order)
    for dish, quantity in checked.lines:
        orders.add_item(
            session,
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                name=dish.name,
                unit_price=dish.price,
                quantity=quantity,
            ),
        )
    orders.add_event(session, OrderEvent(order_id=order.id, status=order.status, created_at=now))
    await carts.clear(session, cart.id)
    cart.restaurant_id = None
    cart.version += 1

    await session.flush()
    response = await to_response(session, order)
    await session.commit()
    return response
