from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_session
from app.services import auth

_bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_auth_context(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> auth.AuthContext:
    """The only source of user identity for protected routes."""
    if credentials is None:
        raise auth.unauthorized()
    return await auth.authenticate(session, credentials.credentials)


CurrentAuth = Annotated[auth.AuthContext, Depends(get_auth_context)]


def _limit(request: Request, scope: str, per_minute: int) -> None:
    client = request.client.host if request.client else "unknown"
    if not request.app.state.rate_limiter.allow(f"{scope}:{client}", per_minute):
        raise AppError("rate_limited", "Too many requests. Try again in a minute.", 429)


def limit_auth(request: Request) -> None:
    _limit(request, "auth", get_settings().auth_rate_limit_per_minute)


def limit_eval(request: Request) -> None:
    _limit(request, "eval", get_settings().eval_rate_limit_per_minute)
