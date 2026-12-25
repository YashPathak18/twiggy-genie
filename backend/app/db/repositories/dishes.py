from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Dish, Restaurant


async def get(session: AsyncSession, dish_id: str) -> Dish | None:
    return await session.get(Dish, dish_id)


async def for_restaurant(session: AsyncSession, restaurant_id: str) -> list[Dish]:
    result = await session.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
    )
    return list(result)


async def in_city(
    session: AsyncSession, city: str, cuisine: str | None, min_rating: float | None
) -> list[tuple[Restaurant, Dish]]:
    query = select(Restaurant, Dish).join(Dish).where(Restaurant.city == city)
    if cuisine:
        query = query.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)
    result = await session.execute(query.order_by(Restaurant.id, Dish.id))
    return [(restaurant, dish) for restaurant, dish in result]
