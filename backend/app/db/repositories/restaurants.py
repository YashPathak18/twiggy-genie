from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Restaurant


async def find_city_centre(session: AsyncSession, city_key: str) -> tuple[str, float, float] | None:
    """Return the stored city name and the average position of its restaurants."""
    result = await session.execute(
        select(Restaurant.city, func.avg(Restaurant.lat), func.avg(Restaurant.lng))
        .where(func.lower(Restaurant.city) == city_key)
        .group_by(Restaurant.city)
    )
    row = result.one_or_none()
    return None if row is None else (row[0], float(row[1]), float(row[2]))


async def get(session: AsyncSession, restaurant_id: str) -> Restaurant | None:
    return await session.get(Restaurant, restaurant_id)
