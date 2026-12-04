from __future__ import annotations

from typing import TYPE_CHECKING

from backend.infrastructure.messaging.celery_app import (
    EXCHANGE_NAME,
    QUEUE_NAME,
    ROUTING_KEY,
)
from backend.infrastructure.messaging.document_tasks import (
    PROCESS_DOCUMENT_TASK_NAME,
)
from backend.infrastructure.messaging.tasks import PROBE_TASK_NAME

if TYPE_CHECKING:
    from uuid import UUID

    from celery import Celery


def publish_probe(
    application: Celery,
    label: str,
    delay_seconds: int = 0,
) -> str:
    """Publish a diagnostic task and return its identifier."""
    result = application.send_task(
        PROBE_TASK_NAME,
        kwargs={
            "label": label,
            "delay_seconds": delay_seconds,
        },
        queue=QUEUE_NAME,
        exchange=EXCHANGE_NAME,
        routing_key=ROUTING_KEY,
    )

    return result.id


def publish_job(
    application: Celery,
    job_id: UUID,
) -> None:
    """Publish a persistent job using its stable task identifier."""
    _ = application.send_task(
        PROCESS_DOCUMENT_TASK_NAME,
        task_id=str(job_id),
        kwargs={"job_id": str(job_id)},
        queue=QUEUE_NAME,
        exchange=EXCHANGE_NAME,
        routing_key=ROUTING_KEY,
    )
