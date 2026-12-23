"""Password hashing and opaque token helpers."""

import asyncio
import hashlib
import secrets
from concurrent.futures import ThreadPoolExecutor

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# OWASP minimum for Argon2id: 19 MiB, 2 iterations, 1 lane.
_hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)
# Hashing is CPU and memory heavy: keep it off the event loop and cap how much runs at once.
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="argon2")
# Verified against when an email is unknown, so both failures cost the same time.
_dummy_hash = _hasher.hash(secrets.token_urlsafe(32))

TOKEN_BYTES = 32  # 256 bits


async def hash_password(password: str) -> str:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _hasher.hash, password)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


async def verify_password(password_hash: str | None, password: str) -> bool:
    loop = asyncio.get_running_loop()
    matches = await loop.run_in_executor(_executor, _verify, password_hash or _dummy_hash, password)
    return matches and password_hash is not None


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def generate_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
