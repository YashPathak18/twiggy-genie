import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Profile


async def get(session: AsyncSession, user_id: uuid.UUID) -> Profile | None:
    return await session.get(Profile, user_id)


def add(session: AsyncSession, profile: Profile) -> None:
    session.add(profile)
