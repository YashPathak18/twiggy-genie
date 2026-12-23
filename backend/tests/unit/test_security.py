from app.core import security


async def test_password_is_hashed_with_argon2id_and_verifies() -> None:
    hashed = await security.hash_password("correct horse battery")

    assert hashed.startswith("$argon2id$")
    assert await security.verify_password(hashed, "correct horse battery")
    assert not await security.verify_password(hashed, "wrong password")


async def test_unknown_user_or_broken_hash_never_verifies() -> None:
    assert not await security.verify_password(None, "anything at all")
    assert not await security.verify_password("not-a-hash", "anything at all")


def test_tokens_are_256_bit_unique_and_hashed_with_sha256() -> None:
    first, second = security.generate_token(), security.generate_token()

    assert first != second
    assert len(first) == 43  # 32 random bytes, URL-safe base64 without padding
    assert len(security.hash_token(first)) == 64
    assert security.hash_token(first) != first
