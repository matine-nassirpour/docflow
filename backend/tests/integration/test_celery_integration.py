from __future__ import annotations

from itertools import combinations
from typing import TYPE_CHECKING

import pytest
from celery.backends.redis import RedisBackend
from celery.result import AsyncResult
from pydantic import BaseModel

from backend.core.config import CelerySettings
from backend.infrastructure.messaging.celery_app import (
    create_celery_app,
)
from backend.infrastructure.messaging.producer import (
    publish_probe,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from celery import Celery

pytestmark = pytest.mark.integration

EXPECTED_WORKERS = {"worker-1", "worker-2"}
RESULT_TIMEOUT_SECONDS = 30


class ProbeResult(BaseModel):
    """Expected result of a distributed diagnostic task."""

    label: str
    worker: str
    started_ns: int
    finished_ns: int
    duration_ms: int


@pytest.fixture
def settings() -> CelerySettings:
    return CelerySettings()


@pytest.fixture
def reader(settings: CelerySettings) -> Iterator[Celery]:
    """Provide a Celery result reader with explicit resource cleanup."""
    with create_celery_app(settings) as application:
        backend = application.backend

        try:
            yield application
        finally:
            if isinstance(backend, RedisBackend):
                try:
                    backend.result_consumer.stop()  # pyright: ignore[reportUnknownMemberType, reportAttributeAccessIssue]
                finally:
                    backend.client.connection_pool.disconnect()


def read_probe_result(
    application: Celery,
    task_id: str,
) -> ProbeResult:
    """Retrieve and validate a task result from Redis."""
    result: AsyncResult[object] = AsyncResult(
        task_id,
        app=application,
    )

    try:
        payload = result.get(
            timeout=RESULT_TIMEOUT_SECONDS,
        )

        assert result.successful()
        assert result.state == "SUCCESS"

        return ProbeResult.model_validate(
            payload,
            strict=True,
        )
    finally:
        result.forget()


def test_distributed_task_result(
    settings: CelerySettings,
    reader: Celery,
) -> None:
    with create_celery_app(settings) as producer:
        task_id = publish_probe(
            producer,
            label="integration-test",
            delay_seconds=0,
        )

    result = read_probe_result(reader, task_id)

    assert result.label == "integration-test"
    assert result.worker in EXPECTED_WORKERS
    assert result.finished_ns >= result.started_ns
    assert result.duration_ms >= 0


def test_workload_is_distributed_and_parallel(
    settings: CelerySettings,
    reader: Celery,
) -> None:
    labels = [f"parallel-probe-{index}" for index in range(6)]

    with create_celery_app(settings) as producer:
        task_ids = [
            publish_probe(
                producer,
                label=label,
                delay_seconds=2,
            )
            for label in labels
        ]

    results = [read_probe_result(reader, task_id) for task_id in task_ids]

    assert len(set(task_ids)) == len(labels)
    assert {result.label for result in results} == set(labels)
    assert {result.worker for result in results} == EXPECTED_WORKERS

    assert any(
        first.worker != second.worker
        and max(
            first.started_ns,
            second.started_ns,
        )
        < min(
            first.finished_ns,
            second.finished_ns,
        )
        for first, second in combinations(results, 2)
    ), "Tasks did not execute concurrently on separate workers"


def test_distributed_task_failure(
    settings: CelerySettings,
    reader: Celery,
) -> None:
    with create_celery_app(settings) as producer:
        task_id = publish_probe(
            producer,
            label="failure-probe",
            delay_seconds=-1,
        )

    result: AsyncResult[object] = AsyncResult(
        task_id,
        app=reader,
    )

    try:
        with pytest.raises(
            ValueError,
            match="Probe delay must be between 0 and 5 seconds",
        ):
            _ = result.get(
                timeout=RESULT_TIMEOUT_SECONDS,
            )

        assert result.failed()
        assert result.state == "FAILURE"

    finally:
        result.forget()
