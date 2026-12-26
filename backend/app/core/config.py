from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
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
    confirmation_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    simulator_speed: float = Field(default=1.0, gt=0)  # 60 makes a minute pass each second
    mcp_rate_limit_per_minute: int = Field(default=120, ge=1)
    # Comma-separated. Add the public hostname when you deploy.
    mcp_allowed_hosts: str = "localhost,localhost:*,127.0.0.1,127.0.0.1:*"
    mcp_allowed_origins: str = "http://localhost:*,http://127.0.0.1:*"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    mcp_url: str = "http://127.0.0.1:8000/mcp"  # where the web chat reaches MCP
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
