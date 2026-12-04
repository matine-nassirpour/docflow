import pytest

from backend.core.config import Settings

pytestmark = pytest.mark.unit


def test_settings_default_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DOCFLOW_APP_NAME", raising=False)
    monkeypatch.delenv("DOCFLOW_APP_VERSION", raising=False)

    settings = Settings()

    assert settings.app_name == "DocFlow"
    assert settings.app_version == "0.1.0"


def test_settings_environment_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCFLOW_APP_NAME", "DocFlow Test")
    monkeypatch.setenv("DOCFLOW_APP_VERSION", "1.0.0")

    settings = Settings()

    assert settings.app_name == "DocFlow Test"
    assert settings.app_version == "1.0.0"
