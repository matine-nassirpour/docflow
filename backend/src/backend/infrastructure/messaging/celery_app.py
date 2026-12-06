from celery import Celery
from kombu import Exchange, Queue

from backend.application.jobs.lifecycle import MAX_RETRIES
from backend.core.config import CelerySettings
from backend.domain.exceptions import RetryableJobError
from backend.infrastructure.messaging.document_tasks import (
    PROCESS_DOCUMENT_TASK_NAME,
    run_document_job,
)
from backend.infrastructure.messaging.tasks import (
    PROBE_TASK_NAME,
    run_probe,
)

EXCHANGE_NAME = "docflow"
QUEUE_NAME = "documents"
ROUTING_KEY = "documents"

SOFT_TIME_LIMIT_SECONDS = 100
HARD_TIME_LIMIT_SECONDS = 120
RETRY_BACKOFF_SECONDS = 2
RETRY_BACKOFF_MAX_SECONDS = 8


def create_celery_app(settings: CelerySettings) -> Celery:
    """Create and configure the DocFlow Celery application."""
    exchange = Exchange(
        EXCHANGE_NAME,
        type="direct",
        durable=True,
    )

    queue = Queue(
        QUEUE_NAME,
        exchange=exchange,
        routing_key=ROUTING_KEY,
        durable=True,
        queue_arguments={"x-queue-type": "classic"},
    )

    application = Celery(
        "docflow",
        broker=settings.build_broker_url(),
        backend=settings.build_result_backend_url(),
        set_as_current=False,
    )

    application.conf.update(
        task_queues=[queue],
        task_default_queue=QUEUE_NAME,
        task_default_exchange=EXCHANGE_NAME,
        task_default_exchange_type="direct",
        task_default_routing_key=ROUTING_KEY,
        task_create_missing_queues=False,
        task_default_delivery_mode="persistent",
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        result_accept_content=["json"],
        result_expires=settings.result_expires_seconds,
        task_ignore_result=False,
        task_track_started=True,
        task_always_eager=False,
        task_acks_late=False,
        worker_prefetch_multiplier=1,
        worker_concurrency=1,
        worker_send_task_events=True,
        worker_hijack_root_logger=False,
        worker_log_color=False,
        task_send_sent_event=True,
        broker_connection_retry_on_startup=True,
        broker_transport_options={"confirm_publish": True},
        task_publish_retry=True,
        task_publish_retry_policy={
            "max_retries": 3,
            "interval_start": 0.2,
            "interval_step": 0.2,
            "interval_max": 1.0,
        },
        timezone="UTC",
        enable_utc=True,
    )

    _ = application.task(
        name=PROBE_TASK_NAME,
        shared=False,
        lazy=False,
    )(run_probe)

    _ = application.task(
        name=PROCESS_DOCUMENT_TASK_NAME,
        shared=False,
        lazy=False,
        acks_late=True,
        reject_on_worker_lost=True,
        acks_on_timeout=False,
        autoretry_for=(RetryableJobError,),
        max_retries=MAX_RETRIES,
        retry_backoff=RETRY_BACKOFF_SECONDS,
        retry_backoff_max=RETRY_BACKOFF_MAX_SECONDS,
        retry_jitter=False,
        soft_time_limit=SOFT_TIME_LIMIT_SECONDS,
        time_limit=HARD_TIME_LIMIT_SECONDS,
    )(run_document_job)

    return application
