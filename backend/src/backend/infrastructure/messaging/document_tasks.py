import logging
from socket import gethostname
from typing import cast
from uuid import UUID

from celery import current_task

from backend.application.jobs.processing import JobProcessingService
from backend.application.processing.processor import DocumentProcessor
from backend.core.config import (
    DatabaseSettings,
    ProcessingSettings,
    StorageSettings,
)
from backend.core.logging import (
    normalize_identifier,
    request_id_context,
    task_id_context,
)
from backend.domain.exceptions import RetryableJobError
from backend.infrastructure.database.session import create_database_engine
from backend.infrastructure.storage.local_storage import LocalFileStorage

logger = logging.getLogger(__name__)

PROCESS_DOCUMENT_TASK_NAME = "docflow.process_document"


def get_task_identifiers() -> tuple[str | None, str | None]:
    """Read correlation metadata from the current Celery request."""
    request: object = getattr(current_task, "request", None)
    headers: object = getattr(request, "headers", None)

    request_id: str | None = None

    if isinstance(headers, dict):
        values = cast("dict[str, object]", headers)
        request_id = normalize_identifier(values.get("request_id"))

    task_id = normalize_identifier(getattr(request, "id", None))

    return request_id, task_id


def run_document_job(job_id: str) -> dict[str, str]:
    """Execute a correlated document processing task."""
    identifier = str(UUID(job_id))
    request_id, task_id = get_task_identifiers()

    request_token = request_id_context.set(request_id)
    task_token = task_id_context.set(task_id)

    try:
        logger.info(
            "Document task started",
            extra={"job_id": identifier},
        )

        return execute_document_job(identifier)

    except RetryableJobError:
        logger.warning(
            "Document task requires retry",
            extra={"job_id": identifier},
        )
        raise

    except Exception:
        logger.exception(
            "Document task failed",
            extra={"job_id": identifier},
        )
        raise

    finally:
        task_id_context.reset(task_token)
        request_id_context.reset(request_token)


def execute_document_job(job_id: str) -> dict[str, str]:
    """Execute the persistent processing workflow."""
    storage_settings = StorageSettings()
    storage = LocalFileStorage(storage_settings)

    processor = DocumentProcessor(
        ProcessingSettings(),
        storage_settings,
        storage,
    )

    engine = create_database_engine(DatabaseSettings())

    try:
        service = JobProcessingService(
            engine=engine,
            process_document=processor.process,
            worker_name=gethostname(),
        )

        status = service.run(UUID(job_id))

        logger.info(
            "Document task completed",
            extra={
                "job_id": job_id,
                "job_status": status.value,
            },
        )

        return {
            "job_id": job_id,
            "status": status.value,
        }

    finally:
        engine.dispose()
