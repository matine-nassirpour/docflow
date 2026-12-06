from pathlib import Path
from typing import Literal
from urllib.parse import quote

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


class CelerySettings(BaseSettings):
    """RabbitMQ broker and Redis result backend configuration."""

    model_config = SettingsConfigDict(
        env_prefix="CELERY_",
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    broker_host: str = "localhost"

    broker_port: int = Field(
        default=5672,
        ge=1,
        le=65535,
    )

    broker_user: str = Field(
        default="docflow",
        validation_alias="RABBITMQ_DEFAULT_USER",
    )

    broker_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="RABBITMQ_DEFAULT_PASS",
    )

    redis_host: str = "localhost"

    redis_port: int = Field(
        default=6379,
        ge=1,
        le=65535,
    )

    redis_db: int = Field(
        default=0,
        ge=0,
        le=15,
    )

    result_expires_seconds: int = Field(
        default=3600,
        gt=0,
    )

    def build_broker_url(self) -> str:
        """Build the RabbitMQ AMQP connection URL."""
        password = self.broker_password.get_secret_value()

        if not password:
            raise ValueError("RABBITMQ_DEFAULT_PASS must be configured")

        username = quote(self.broker_user, safe="")
        encoded_password = quote(password, safe="")

        return (
            f"amqp://{username}:{encoded_password}"
            f"@{self.broker_host}:{self.broker_port}/%2F"
        )

    def build_result_backend_url(self) -> str:
        """Build the Redis result backend connection URL."""
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


class ProcessingSettings(BaseSettings):
    """Configurable document processing limits."""

    model_config = SettingsConfigDict(
        env_prefix="PROCESSING_",
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    max_excel_rows: int = Field(default=10_000, gt=0)
    max_excel_columns: int = Field(default=256, gt=0)
    max_excel_cells: int = Field(default=1_000_000, gt=0)

    max_pdf_pages: int = Field(default=100, gt=0)
    max_pdf_preview_chars: int = Field(default=5000, gt=0)
    max_pdf_metadata_chars: int = Field(default=1000, gt=0)

    max_image_pixels: int = Field(default=20_000_000, gt=0)
    thumbnail_size: int = Field(default=256, gt=0, le=1024)


class ObservabilitySettings(BaseSettings):
    """Logging and infrastructure monitoring configuration."""

    model_config = SettingsConfigDict(
        env_prefix="OBSERVABILITY_",
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    log_level: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ] = "INFO"

    readiness_timeout_seconds: int = Field(
        default=3,
        ge=1,
        le=10,
    )
