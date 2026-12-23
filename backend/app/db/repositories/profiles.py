from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Profile


def add(session: AsyncSession, profile: Profile) -> None:
    session.add(profile)
