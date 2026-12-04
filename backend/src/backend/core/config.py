from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="DOCFLOW_",
        extra="ignore",
    )

    app_name: str = "DocFlow"
    app_version: str = "0.1.0"
