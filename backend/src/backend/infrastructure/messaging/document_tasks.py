from socket import gethostname
from uuid import UUID

from backend.application.jobs.processing import JobProcessingService
from backend.application.processing.processor import DocumentProcessor
from backend.core.config import (
    DatabaseSettings,
    ProcessingSettings,
    StorageSettings,
)
from backend.infrastructure.database.session import create_database_engine
from backend.infrastructure.storage.local_storage import LocalFileStorage

PROCESS_DOCUMENT_TASK_NAME = "docflow.process_document"


def run_document_job(job_id: str) -> dict[str, str]:
    """Process a persistent document job inside a Celery worker."""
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

        return {
            "job_id": job_id,
            "status": status.value,
        }

    finally:
        engine.dispose()
