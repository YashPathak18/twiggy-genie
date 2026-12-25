from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    app_env: str = "development"
    log_level: str = "INFO"
    token_ttl_hours: int = Field(default=168, ge=1, le=720)
    eval_token_ttl_hours: int = Field(default=168, ge=1, le=720)
    auth_rate_limit_per_minute: int = Field(default=20, ge=1)
    eval_rate_limit_per_minute: int = Field(default=60, ge=1)
    enforce_opening_hours: bool = False  # is_open is always enforced
    eta_road_factor: float = Field(default=1.3, ge=1)
    eta_speed_kmh: float = Field(default=25, gt=0)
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
