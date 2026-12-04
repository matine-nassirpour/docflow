from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="DOCFLOW_",
        extra="ignore",
    )

    app_name: str = "DocFlow"
    app_version: str = "0.1.0"


class DatabaseSettings(BaseSettings):
    """PostgreSQL connection configuration."""

    model_config = SettingsConfigDict(
        env_prefix="POSTGRES_",
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "localhost"
    port: int = Field(default=5432, ge=1, le=65535)
    db: str = "docflow"
    user: str = "docflow"
    password: SecretStr = SecretStr("")

    def build_url(self) -> URL:
        """Build a SQLAlchemy PostgreSQL connection URL."""
        password = self.password.get_secret_value()

        if not password:
            raise ValueError("POSTGRES_PASSWORD must be configured")

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.user,
            password=password,
            host=self.host,
            port=self.port,
            database=self.db,
        )


class StorageSettings(BaseSettings):
    """Local document storage and upload validation settings."""

    model_config = SettingsConfigDict(
        env_prefix="STORAGE_",
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    root_path: Path = Path("var/docflow/storage")

    max_upload_size_bytes: int = Field(
        default=10 * 1024 * 1024,
        gt=0,
    )

    max_xlsx_uncompressed_size_bytes: int = Field(
        default=50 * 1024 * 1024,
        gt=0,
    )

    max_xlsx_entries: int = Field(
        default=2000,
        gt=0,
    )

    chunk_size_bytes: int = Field(
        default=64 * 1024,
        gt=0,
    )
