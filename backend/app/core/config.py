from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    app_env: str = "development"
    log_level: str = "INFO"
    data_dir: Path = Path(__file__).resolve().parents[3] / "data"

    @field_validator("database_url")
    @classmethod
    def use_async_driver(cls, value: str) -> str:
        """Accept a plain postgres:// URL (as Neon prints it) and switch to asyncpg."""
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                value = "postgresql+asyncpg://" + value.removeprefix(prefix)
        return value.replace("sslmode=", "ssl=").replace("&channel_binding=require", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
