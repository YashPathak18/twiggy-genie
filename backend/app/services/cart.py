"""One cart per user, one restaurant per cart, every addition checked."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Cart, CartItem, Profile
from app.db.repositories import carts, dishes, restaurants
from app.domain.restrictions import Restrictions
from app.schemas.cart import CartItemUpdate, CartLine, CartResponse
from app.services.catalog import closed_problem, delivery_eta
from app.services.profile import require_profile


async def _view(session: AsyncSession, profile: Profile, cart: Cart | None) -> CartResponse:
    rows = await carts.items(session, cart.id) if cart else []
    restaurant = None
    if rows and cart and cart.restaurant_id:
        restaurant = await restaurants.get(session, cart.restaurant_id)
    if restaurant is None:
        return CartResponse(
            restaurant_id=None, restaurant_name=None, items=[], total=0, eta_minutes=None
        )

    restrictions = Restrictions.parse(profile.diet, profile.allergens)
    closed = closed_problem(restaurant)
    lines = []
    for item, dish in rows:
        # The profile or the restaurant may have changed since the dish was added.
        problems = [v.message for v in restrictions.violations(dish)]
        if closed:
            problems.append(closed.message)
        if restaurant.city != profile.city:
            problems.append("This restaurant does not deliver to your city.")
        lines.append(
            CartLine(
                dish_id=dish.id,
                name=dish.name,
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=dish.price * item.quantity,
                problem=" ".join(problems) or None,
            )
        )
    return CartResponse(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=lines,
        total=sum(line.line_total for line in lines),
        eta_minutes=delivery_eta(profile, restaurant, max(dish.prep_minutes for _, dish in rows)),
    )


async def view(session: AsyncSession, user_id: uuid.UUID) -> CartResponse:
    profile = await require_profile(session, user_id)
    return await _view(session, profile, await carts.get(session, user_id))


async def set_item(
    session: AsyncSession, user_id: uuid.UUID, update: CartItemUpdate
) -> CartResponse:
    profile = await require_profile(session, user_id)
    cart = await carts.lock(session, user_id)
    item = await carts.get_item(session, cart.id, update.dish_id)

    if update.quantity == 0:
        # Removing is always allowed, even when the dish could no longer be added.
        if item:
            await carts.remove_item(session, item)
            cart.version += 1
            if not await carts.items(session, cart.id):
                cart.restaurant_id = None
    else:
        dish = await dishes.get(session, update.dish_id)
        restaurant = await restaurants.get(session, dish.restaurant_id) if dish else None
        if dish is None or restaurant is None or restaurant.city != profile.city:
            raise AppError("not_found", "Dish not found in your city.", 404)
        violations = Restrictions.parse(profile.diet, profile.allergens).violations(dish)
        closed = closed_problem(restaurant)
        if closed:
            violations.append(closed)
        if violations:
            raise AppError(violations[0].rule.value, violations[0].message, 409)

        if cart.restaurant_id not in (None, restaurant.id):
            if not update.replace_cart:
                raise AppError(
                    "other_restaurant",
                    "Your cart has another restaurant. Set replace_cart to start over.",
                    409,
                )
            await carts.clear(session, cart.id)
            item = None
        cart.restaurant_id = restaurant.id
        if item:
            item.quantity = update.quantity
        else:
            session.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=update.quantity))
        cart.version += 1

    await session.flush()
    response = await _view(session, profile, cart)
    await session.commit()
    return response
