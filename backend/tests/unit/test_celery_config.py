from urllib.parse import unquote, urlsplit

import pytest

from backend.core.config import CelerySettings

pytestmark = pytest.mark.unit


@pytest.fixture
def settings(
    monkeypatch: pytest.MonkeyPatch,
) -> CelerySettings:
    monkeypatch.setenv(
        "RABBITMQ_DEFAULT_USER",
        "docflow",
    )
    monkeypatch.setenv(
        "RABBITMQ_DEFAULT_PASS",
        "test-password",
    )
    monkeypatch.setenv("CELERY_BROKER_HOST", "localhost")
    monkeypatch.setenv("CELERY_BROKER_PORT", "5672")
    monkeypatch.setenv("CELERY_REDIS_HOST", "localhost")
    monkeypatch.setenv("CELERY_REDIS_PORT", "6379")
    monkeypatch.setenv("CELERY_REDIS_DB", "0")
    monkeypatch.setenv(
        "CELERY_RESULT_EXPIRES_SECONDS",
        "3600",
    )

    return CelerySettings()


def test_broker_url(settings: CelerySettings) -> None:
    url = urlsplit(settings.build_broker_url())

    assert url.scheme == "amqp"
    assert url.hostname == "localhost"
    assert url.port == 5672
    assert url.username == "docflow"
    assert url.path == "/%2F"


def test_broker_credentials_are_loaded(
    settings: CelerySettings,
) -> None:
    assert settings.broker_user == "docflow"
    assert (
        settings.broker_password.get_secret_value() == "test-password"
    )  # pragma: allowlist secret


def test_broker_url_encodes_special_characters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "RABBITMQ_DEFAULT_USER",
        "user@example.com",
    )
    monkeypatch.setenv(
        "RABBITMQ_DEFAULT_PASS",
        "password@:/#",
    )

    url = urlsplit(CelerySettings().build_broker_url())

    assert url.username is not None
    assert url.password is not None
    assert unquote(url.username) == "user@example.com"
    assert unquote(url.password) == "password@:/#"  # pragma: allowlist secret


def test_broker_requires_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RABBITMQ_DEFAULT_PASS", "")

    with pytest.raises(
        ValueError,
        match="RABBITMQ_DEFAULT_PASS must be configured",
    ):
        _ = CelerySettings().build_broker_url()


def test_result_backend_url(
    settings: CelerySettings,
) -> None:
    assert settings.build_result_backend_url() == "redis://localhost:6379/0"


def test_docker_service_hostnames(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CELERY_BROKER_HOST", "rabbitmq")
    monkeypatch.setenv("CELERY_REDIS_HOST", "redis")
    monkeypatch.setenv(
        "RABBITMQ_DEFAULT_PASS",
        "test-password",
    )

    settings = CelerySettings()

    broker_url = urlsplit(settings.build_broker_url())
    redis_url = urlsplit(settings.build_result_backend_url())

    assert broker_url.hostname == "rabbitmq"
    assert redis_url.hostname == "redis"


def test_custom_result_backend_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CELERY_REDIS_HOST", "localhost")
    monkeypatch.setenv("CELERY_REDIS_PORT", "6380")
    monkeypatch.setenv("CELERY_REDIS_DB", "2")

    settings = CelerySettings()

    assert settings.build_result_backend_url() == "redis://localhost:6380/2"
