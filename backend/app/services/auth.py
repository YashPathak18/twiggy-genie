"""Authentication use cases, shared by REST and (later) MCP."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Token, User
from app.db.repositories import tokens, users

MAX_TOKEN_LENGTH = 128


@dataclass(frozen=True)
class AuthContext:
    user_id: uuid.UUID
    token_hash: str


@dataclass(frozen=True)
class IssuedToken:
    value: str  # shown to the client once, never stored
    expires_at: datetime


def unauthorized() -> AppError:
    return AppError("unauthorized", "Missing, invalid or expired token.", 401)


def issue_token(
    session: AsyncSession, user_id: uuid.UUID, kind: str, ttl_hours: int
) -> IssuedToken:
    value = security.generate_token()
    expires_at = utc_now() + timedelta(hours=ttl_hours)
    tokens.add(
        session,
        Token(
            token_hash=security.hash_token(value),
            user_id=user_id,
            kind=kind,
            expires_at=expires_at,
        ),
    )
    return IssuedToken(value, expires_at)


async def register(session: AsyncSession, email: str, password: str) -> tuple[User, IssuedToken]:
    user = User(email=email, password_hash=await security.hash_password(password))
    try:
        await users.add(session, user)
    except IntegrityError as error:
        await session.rollback()
        # The unique constraint decides, so two parallel requests cannot both succeed.
        if "uq_users_email" in str(error.orig):
            raise AppError("email_taken", "This email is already registered.", 409) from None
        raise
    token = issue_token(session, user.id, "session", get_settings().token_ttl_hours)
    await session.commit()
    return user, token


async def login(session: AsyncSession, email: str, password: str) -> IssuedToken:
    user = await users.get_by_email(session, email)
    stored = user.password_hash if user else None
    matches = await security.verify_password(stored, password)
    if user is None or stored is None or not matches:
        raise AppError("invalid_credentials", "Invalid email or password.", 401)
    if security.password_needs_rehash(stored):
        user.password_hash = await security.hash_password(password)
    token = issue_token(session, user.id, "session", get_settings().token_ttl_hours)
    await session.commit()
    return token


async def authenticate(session: AsyncSession, raw_token: str) -> AuthContext:
    if len(raw_token) > MAX_TOKEN_LENGTH:
        raise unauthorized()
    token = await tokens.find_active(session, security.hash_token(raw_token), utc_now())
    if token is None:
        raise unauthorized()
    return AuthContext(user_id=token.user_id, token_hash=token.token_hash)


async def logout(session: AsyncSession, auth: AuthContext) -> None:
    await tokens.revoke(session, auth.user_id, auth.token_hash, utc_now())
    await session.commit()


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await users.get_by_id(session, user_id)
    if user is None:
        raise unauthorized()
    return user
