import pytest

from backend.core.config import DatabaseSettings

pytestmark = pytest.mark.unit


def test_database_url_uses_postgresql_psycopg(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_HOST", "localhost")
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setenv("POSTGRES_DB", "docflow")
    monkeypatch.setenv("POSTGRES_USER", "docflow")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-password")

    url = DatabaseSettings().build_url()

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "localhost"
    assert url.port == 5432
    assert url.database == "docflow"
    assert url.username == "docflow"
    assert url.password == "test-password"  # pragma: allowlist secret


def test_database_url_supports_special_characters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "test@password:/#")

    url = DatabaseSettings().build_url()

    assert url.password == "test@password:/#"  # pragma: allowlist secret


def test_database_url_hides_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-password")

    url = DatabaseSettings().build_url()

    assert "test-password" not in str(url)
    assert "***" in str(url)


def test_database_url_requires_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "")

    with pytest.raises(
        ValueError,
        match="POSTGRES_PASSWORD must be configured",
    ):
        _ = DatabaseSettings().build_url()


def test_database_settings_support_docker_hostname(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_HOST", "postgres")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-password")

    url = DatabaseSettings().build_url()

    assert url.host == "postgres"
