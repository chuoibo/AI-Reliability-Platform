"""Load database configuration explicitly, independently of the HTTP application."""

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class DatabaseSettings(BaseSettings):
    """Connection limits apply to each engine. Timeouts are in seconds."""

    model_config = SettingsConfigDict(
        env_prefix="RELIABILITY_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    database_url: SecretStr = Field(repr=False, exclude=True)
    db_pool_size: int = Field(default=5, gt=0)
    db_max_overflow: int = Field(default=5, ge=0)
    db_pool_timeout: float = Field(default=10, gt=0, allow_inf_nan=False)
    db_connect_timeout: float = Field(default=5, gt=0, allow_inf_nan=False)
    db_statement_timeout: float = Field(default=5, ge=0.001, le=2147483.647, allow_inf_nan=False)
    db_lock_timeout: float = Field(default=1, ge=0.001, le=2147483.647, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_ingest_timeouts(self) -> "DatabaseSettings":
        if int(self.db_lock_timeout * 1000) >= int(self.db_statement_timeout * 1000):
            raise ValueError("db_lock_timeout must be shorter than db_statement_timeout in ms")
        return self

    @model_validator(mode="before")
    @classmethod
    def protect_credentials(cls, values: object) -> object:
        # Field validation errors retain their original input even with hide_input_in_errors.
        if isinstance(values, dict) and isinstance(url := values.get("database_url"), str):
            return {**values, "database_url": SecretStr(url)}
        return values

    @field_validator("database_url")
    @classmethod
    def validate_url(cls, value: SecretStr) -> SecretStr:
        try:
            url = make_url(value.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("Invalid database URL") from None
        if url.drivername != "postgresql+asyncpg" or not url.host or not url.database:
            raise ValueError("Expected a postgresql+asyncpg URL with a host and database")
        if "@" in url.host or any(char.isspace() for char in url.host) or not url.database.strip():
            raise ValueError("Invalid database host or database name")
        if url.port is not None and not 1 <= url.port <= 65535:
            raise ValueError("Invalid database port")
        if "password" in url.query:
            raise ValueError("Database passwords must not appear in query parameters")
        return value
