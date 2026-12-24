from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str | None = None
    cors_origins: str = "http://localhost:5173"
    database_connect_timeout_seconds: int = Field(default=3, ge=1, le=30)
    database_pool_timeout_seconds: int = Field(default=3, ge=1, le=30)
    log_level: Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"] = "INFO"

    @field_validator("database_url")
    @classmethod
    def require_postgres_psycopg(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must use the supported postgresql+psycopg scheme.")
        return value

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
