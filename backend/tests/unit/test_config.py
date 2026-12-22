from app.core.config import Settings


def test_neon_style_url_is_adapted_for_asyncpg() -> None:
    settings = Settings(
        database_url="postgresql://u:p@host/db?sslmode=require&channel_binding=require"
    )

    assert settings.database_url == "postgresql+asyncpg://u:p@host/db?ssl=require"
