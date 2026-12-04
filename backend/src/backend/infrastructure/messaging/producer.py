from __future__ import annotations

from typing import TYPE_CHECKING

from backend.infrastructure.messaging.celery_app import (
    EXCHANGE_NAME,
    QUEUE_NAME,
    ROUTING_KEY,
)
from backend.infrastructure.messaging.tasks import PROBE_TASK_NAME

if TYPE_CHECKING:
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
