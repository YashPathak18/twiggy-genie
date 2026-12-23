import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Token


def add(session: AsyncSession, token: Token) -> None:
    session.add(token)


async def find_active(session: AsyncSession, token_hash: str, now: datetime) -> Token | None:
    result = await session.execute(
        select(Token).where(
            Token.token_hash == token_hash,
            Token.revoked_at.is_(None),
            Token.expires_at > now,
        )
    )
    return result.scalar_one_or_none()


async def revoke(session: AsyncSession, user_id: uuid.UUID, token_hash: str, now: datetime) -> None:
    await session.execute(
        update(Token)
        .where(
            Token.user_id == user_id,
            Token.token_hash == token_hash,
            Token.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
