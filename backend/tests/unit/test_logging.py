import json
import logging
from types import SimpleNamespace
from unittest.mock import create_autospec
from uuid import uuid4

import pytest
from celery import Celery

from backend.core.config import ObservabilitySettings
from backend.core.logging import (
    JsonLogFormatter,
    normalize_identifier,
    request_id_context,
    task_id_context,
)
from backend.infrastructure.messaging import document_tasks
from backend.infrastructure.messaging.producer import publish_job

pytestmark = pytest.mark.unit


def make_record(
    message: str = "Sample event",
    logger_name: str = "backend.tests",
) -> logging.LogRecord:
    return logging.LogRecord(
        name=logger_name,
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )


def test_json_log_format() -> None:
    formatter = JsonLogFormatter("api")
    record = make_record()

    payload = json.loads(formatter.format(record))

    assert payload["timestamp"].endswith("+00:00")
    assert payload["level"] == "INFO"
    assert payload["service"] == "api"
    assert payload["logger"] == "backend.tests"
    assert payload["message"] == "Sample event"
    assert payload["hostname"]


def test_log_context_is_included() -> None:
    request_id = str(uuid4())
    task_id = str(uuid4())

    request_token = request_id_context.set(request_id)
    task_token = task_id_context.set(task_id)

    try:
        formatter = JsonLogFormatter("celery-worker")
        payload = json.loads(formatter.format(make_record()))

        assert payload["request_id"] == request_id
        assert payload["task_id"] == task_id

    finally:
        task_id_context.reset(task_token)
        request_id_context.reset(request_token)

    assert request_id_context.get() is None
    assert task_id_context.get() is None


def test_log_context_fields_are_allowlisted() -> None:
    job_id = str(uuid4())

    record = logging.getLogger("backend.tests").makeRecord(
        name="backend.tests",
        level=logging.INFO,
        fn=__file__,
        lno=1,
        msg="Job outcome persisted",
        args=(),
        exc_info=None,
        extra={
            "job_id": job_id,
            "job_status": "SUCCEEDED",
            "duration_ms": 12.5,
            "attempt_count": 1,
            "authorization": "Private sample",
            "document_content": "Private content",
        },
    )

    serialized = JsonLogFormatter("api").format(record)
    payload = json.loads(serialized)

    assert payload["job_id"] == job_id
    assert payload["job_status"] == "SUCCEEDED"
    assert payload["duration_ms"] == 12.5
    assert payload["attempt_count"] == 1

    assert "authorization" not in payload
    assert "document_content" not in payload
    assert "Private" not in serialized


def test_third_party_messages_are_sanitized() -> None:
    record = make_record(
        message="Private connection information",
        logger_name="kombu.connection",
    )

    serialized = JsonLogFormatter("api").format(record)
    payload = json.loads(serialized)

    assert payload["message"] == "Third-party log event"
    assert "Private connection information" not in serialized


def test_exception_details_are_sanitized() -> None:
    exception = RuntimeError("Private exception details")

    record = logging.LogRecord(
        name="backend.tests",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="Operation failed",
        args=(),
        exc_info=(
            type(exception),
            exception,
            exception.__traceback__,
        ),
    )

    serialized = JsonLogFormatter("api").format(record)
    payload = json.loads(serialized)

    assert payload["error_type"] == "RuntimeError"
    assert "Private exception details" not in serialized
    assert "traceback" not in payload


def test_newlines_do_not_create_multiple_log_lines() -> None:
    record = make_record("First line\nSecond line")

    serialized = JsonLogFormatter("api").format(record)

    assert len(serialized.splitlines()) == 1

    assert json.loads(serialized)["message"] == ("First line\nSecond line")


@pytest.mark.parametrize(
    "value",
    [
        None,
        123,
        "",
        "invalid-identifier",
        "invalid\nidentifier",
    ],
)
def test_invalid_correlation_identifiers(
    value: object,
) -> None:
    assert normalize_identifier(value) is None


def test_valid_correlation_identifier() -> None:
    identifier = uuid4()

    assert normalize_identifier(str(identifier).upper()) == str(identifier)


def test_observability_settings_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "OBSERVABILITY_LOG_LEVEL",
        "DEBUG",
    )

    monkeypatch.setenv(
        "OBSERVABILITY_READINESS_TIMEOUT_SECONDS",
        "5",
    )

    settings = ObservabilitySettings()

    assert settings.log_level == "DEBUG"
    assert settings.readiness_timeout_seconds == 5


def test_producer_propagates_request_id() -> None:
    application = create_autospec(
        Celery,
        instance=True,
    )

    job_id = uuid4()
    request_id = str(uuid4())

    token = request_id_context.set(request_id)

    try:
        publish_job(application, job_id)
    finally:
        request_id_context.reset(token)

    application.send_task.assert_called_once_with(
        document_tasks.PROCESS_DOCUMENT_TASK_NAME,
        task_id=str(job_id),
        kwargs={"job_id": str(job_id)},
        headers={"request_id": request_id},
        queue="documents",
        exchange="docflow",
        routing_key="documents",
    )


def test_producer_supports_non_http_submission() -> None:
    application = create_autospec(
        Celery,
        instance=True,
    )

    job_id = uuid4()
    token = request_id_context.set(None)

    try:
        publish_job(application, job_id)
    finally:
        request_id_context.reset(token)

    application.send_task.assert_called_once_with(
        document_tasks.PROCESS_DOCUMENT_TASK_NAME,
        task_id=str(job_id),
        kwargs={"job_id": str(job_id)},
        headers={},
        queue="documents",
        exchange="docflow",
        routing_key="documents",
    )


def test_worker_restores_correlation_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = str(uuid4())
    request_id = str(uuid4())
    task_id = str(uuid4())

    monkeypatch.setattr(
        document_tasks,
        "current_task",
        SimpleNamespace(
            request=SimpleNamespace(
                id=task_id,
                headers={"request_id": request_id},
            ),
        ),
    )

    def execute(identifier: str) -> dict[str, str]:
        assert identifier == job_id
        assert request_id_context.get() == request_id
        assert task_id_context.get() == task_id

        return {
            "job_id": identifier,
            "status": "SUCCEEDED",
        }

    monkeypatch.setattr(
        document_tasks,
        "execute_document_job",
        execute,
    )

    result = document_tasks.run_document_job(job_id)

    assert result["status"] == "SUCCEEDED"
    assert request_id_context.get() is None
    assert task_id_context.get() is None


def test_worker_clears_context_after_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        document_tasks,
        "current_task",
        SimpleNamespace(
            request=SimpleNamespace(
                id=str(uuid4()),
                headers={"request_id": str(uuid4())},
            ),
        ),
    )

    def fail(_identifier: str) -> dict[str, str]:
        raise RuntimeError("Simulated processing failure")

    monkeypatch.setattr(
        document_tasks,
        "execute_document_job",
        fail,
    )

    with pytest.raises(RuntimeError):
        _ = document_tasks.run_document_job(str(uuid4()))

    assert request_id_context.get() is None
    assert task_id_context.get() is None
