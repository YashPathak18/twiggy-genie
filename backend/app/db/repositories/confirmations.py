import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Confirmation


def add(session: AsyncSession, confirmation: Confirmation) -> None:
    session.add(confirmation)


async def lock(
    session: AsyncSession, user_id: uuid.UUID, confirmation_id: str
) -> Confirmation | None:
    result = await session.scalars(
        select(Confirmation)
        .where(Confirmation.id == confirmation_id, Confirmation.user_id == user_id)
        .with_for_update()
    )
    return result.one_or_none()
