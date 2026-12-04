import pytest

from backend.core.config import CelerySettings
from backend.infrastructure.messaging.celery_app import (
    EXCHANGE_NAME,
    QUEUE_NAME,
    ROUTING_KEY,
    create_celery_app,
)
from backend.infrastructure.messaging.document_tasks import (
    PROCESS_DOCUMENT_TASK_NAME,
)
from backend.infrastructure.messaging.tasks import (
    PROBE_TASK_NAME,
)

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

    monkeypatch.delenv(
        "CELERY_BROKER_URL",
        raising=False,
    )
    monkeypatch.delenv(
        "CELERY_RESULT_BACKEND",
        raising=False,
    )

    return CelerySettings()


def test_celery_connections(
    settings: CelerySettings,
) -> None:
    with create_celery_app(settings) as application:
        assert application.conf.broker_url == settings.build_broker_url()
        assert application.conf.result_backend == settings.build_result_backend_url()


def test_celery_routing_configuration(
    settings: CelerySettings,
) -> None:
    with create_celery_app(settings) as application:
        assert application.conf.task_default_queue == QUEUE_NAME
        assert application.conf.task_default_exchange == EXCHANGE_NAME
        assert application.conf.task_default_exchange_type == "direct"
        assert application.conf.task_default_routing_key == ROUTING_KEY
        assert not application.conf.task_create_missing_queues


def test_celery_serialization_configuration(
    settings: CelerySettings,
) -> None:
    with create_celery_app(settings) as application:
        assert application.conf.task_serializer == "json"
        assert application.conf.result_serializer == "json"
        assert application.conf.accept_content == ["json"]
        assert not application.conf.task_always_eager


def test_celery_worker_configuration(
    settings: CelerySettings,
) -> None:
    with create_celery_app(settings) as application:
        assert application.conf.worker_concurrency == 1
        assert application.conf.worker_prefetch_multiplier == 1
        assert application.conf.task_track_started
        assert not application.conf.task_acks_late


def test_celery_result_expiration(
    settings: CelerySettings,
) -> None:
    with create_celery_app(settings) as application:
        assert application.conf.result_expires == 3600


def test_probe_task_is_registered(
    settings: CelerySettings,
) -> None:
    with create_celery_app(settings) as application:
        assert PROBE_TASK_NAME in application.tasks


def test_document_task_is_registered(
    settings: CelerySettings,
) -> None:
    with create_celery_app(settings) as application:
        assert PROCESS_DOCUMENT_TASK_NAME in application.tasks


def test_publisher_confirm_is_enabled(
    settings: CelerySettings,
) -> None:
    with create_celery_app(settings) as application:
        assert application.conf.broker_transport_options == {"confirm_publish": True}
