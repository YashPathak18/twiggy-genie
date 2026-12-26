from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_sessionmaker

SessionFactory = Callable[[], AsyncSession]


def default_sessions() -> AsyncSession:
    return get_sessionmaker()()
