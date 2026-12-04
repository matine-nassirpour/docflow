from __future__ import annotations

import logging
import sys
from io import BytesIO
from time import monotonic, sleep
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from celery.result import AsyncResult
from openpyxl import Workbook
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import delete

from backend.application.jobs.lifecycle import (
    MAX_ATTEMPTS,
    is_terminal,
)
from backend.application.jobs.submission import JobSubmissionService
from backend.core.config import (
    CelerySettings,
    DatabaseSettings,
    StorageSettings,
)
from backend.domain.enums import JobStatus
from backend.infrastructure.database.models import Document, ProcessingJob
from backend.infrastructure.database.session import (
    create_database_engine,
    create_session_factory,
)
from backend.infrastructure.messaging.celery_app import (
    EXCHANGE_NAME,
    QUEUE_NAME,
    ROUTING_KEY,
    create_celery_app,
)
from backend.infrastructure.messaging.document_tasks import (
    PROCESS_DOCUMENT_TASK_NAME,
)
from backend.infrastructure.messaging.producer import publish_job
from backend.infrastructure.storage.local_storage import LocalFileStorage

if TYPE_CHECKING:
    from celery import Celery
    from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

WAIT_TIMEOUT_SECONDS = 60
POLL_INTERVAL_SECONDS = 0.05


def create_pdf() -> bytes:
    writer = PdfWriter()

    try:
        _ = writer.add_blank_page(width=595, height=842)

        with BytesIO() as output:
            _ = writer.write(output)
            return output.getvalue()

    finally:
        writer.close()


def create_excel() -> bytes:
    workbook = Workbook()

    try:
        sheet = workbook["Sheet"]
        sheet.append(["Product", "Quantity"])
        sheet.append(["Laptop", 10])

        with BytesIO() as output:
            workbook.save(output)
            return output.getvalue()

    finally:
        workbook.close()


def create_image() -> bytes:
    with (
        Image.new("RGB", (800, 400), color="blue") as image,
        BytesIO() as output,
    ):
        image.save(output, format="PNG")
        return output.getvalue()


def scenario_document(scenario: str) -> tuple[str, bytes]:
    match scenario:
        case "excel":
            return "e2e.xlsx", create_excel()

        case "image":
            return "e2e.png", create_image()

        case "rejected":
            return "e2e.pdf", b"%PDF-1.7\nInvalid PDF content"

        case _:
            return "e2e.pdf", create_pdf()


def read_job(
    sessions: sessionmaker[Session],
    job_id: UUID,
) -> ProcessingJob:
    with sessions() as session:
        job = session.get(ProcessingJob, job_id)
        assert job is not None
        return job


def read_document(
    sessions: sessionmaker[Session],
    document_id: UUID,
) -> Document:
    with sessions() as session:
        document = session.get(Document, document_id)
        assert document is not None
        return document


def wait_for_status(
    sessions: sessionmaker[Session],
    job_id: UUID,
    expected: JobStatus,
) -> ProcessingJob:
    deadline = monotonic() + WAIT_TIMEOUT_SECONDS

    while monotonic() < deadline:
        job = read_job(sessions, job_id)

        if job.status == expected:
            return job

        if is_terminal(job.status):
            raise AssertionError(f"Job {job_id} unexpectedly reached {job.status}")

        sleep(POLL_INTERVAL_SECONDS)

    raise TimeoutError(f"Job {job_id} did not reach {expected}")


def verify_redis_result(
    application: Celery,
    task_id: str,
    job_id: UUID,
    expected: JobStatus,
) -> None:
    result: AsyncResult[object] = AsyncResult(
        task_id,
        app=application,
    )

    try:
        payload = result.get(
            timeout=WAIT_TIMEOUT_SECONDS,
        )

        assert payload == {
            "job_id": str(job_id),
            "status": expected.value,
        }

        assert result.successful()

    finally:
        result.forget()


def verify_duplicate_delivery(
    application: Celery,
    sessions: sessionmaker[Session],
    job_id: UUID,
) -> None:
    before = read_job(sessions, job_id)

    duplicate_id = str(uuid4())

    # A separate task ID makes the duplicate delivery observable in Redis.
    _ = application.send_task(
        PROCESS_DOCUMENT_TASK_NAME,
        task_id=duplicate_id,
        kwargs={"job_id": str(job_id)},
        queue=QUEUE_NAME,
        exchange=EXCHANGE_NAME,
        routing_key=ROUTING_KEY,
    )

    verify_redis_result(
        application,
        duplicate_id,
        job_id,
        JobStatus.SUCCEEDED,
    )

    after = read_job(sessions, job_id)

    assert after.attempt_count == before.attempt_count
    assert after.started_at == before.started_at
    assert after.finished_at == before.finished_at
    assert after.result == before.result
    assert after.worker_name == before.worker_name


def verify_business_result(
    scenario: str,
    job: ProcessingJob,
    storage: LocalFileStorage,
) -> None:
    result = job.result
    assert result is not None

    match scenario:
        case "excel":
            assert result["document_type"] == "EXCEL"
            assert result["worksheet_count"] == 1

        case "image":
            assert result["document_type"] == "IMAGE"
            assert result["width"] == 800
            assert result["height"] == 400
            assert result["thumbnail_width"] == 256

            thumbnail = result["thumbnail_storage_path"]
            assert isinstance(thumbnail, str)

            with Image.open(storage.get_thumbnail_path(thumbnail)) as image:
                assert image.format == "PNG"
                assert image.size == (256, 128)
                _ = image.load()

        case _:
            assert result["document_type"] == "PDF"
            assert result["page_count"] == 1


def cleanup_job(
    sessions: sessionmaker[Session],
    storage: LocalFileStorage,
    job_id: UUID,
) -> None:
    job = read_job(sessions, job_id)

    if not is_terminal(job.status):
        logger.warning(
            "Retaining unfinished E2E job for investigation",
            extra={"job_id": str(job_id)},
        )
        return

    document = read_document(
        sessions,
        job.document_id,
    )

    result = job.result

    if result is not None:
        thumbnail = result.get("thumbnail_storage_path")

        if isinstance(thumbnail, str):
            storage.delete_thumbnail(thumbnail)

    with sessions.begin() as session:
        _ = session.execute(delete(ProcessingJob).where(ProcessingJob.id == job_id))

        _ = session.execute(delete(Document).where(Document.id == document.id))

    storage.delete(document.storage_path)


def run_retry_scenario(
    scenario: str,
    application: Celery,
    sessions: sessionmaker[Session],
    storage: LocalFileStorage,
    job_id: UUID,
) -> JobStatus:
    job = read_job(sessions, job_id)
    document = read_document(sessions, job.document_id)

    source = storage.get_path(document.storage_path)
    hidden = source.with_suffix(".e2e-hidden")

    _ = source.rename(hidden)

    try:
        publish_job(application, job_id)

        if scenario == "exhausted":
            failed = wait_for_status(
                sessions,
                job_id,
                JobStatus.FAILED,
            )

            assert failed.attempt_count == MAX_ATTEMPTS
            assert failed.error_code == "ATTEMPTS_EXHAUSTED"

            return JobStatus.FAILED

        retrying = wait_for_status(
            sessions,
            job_id,
            JobStatus.RETRYING,
        )

        assert retrying.attempt_count >= 1
        assert retrying.error_code == "STORAGE_UNAVAILABLE"

    finally:
        _ = hidden.rename(source)

    completed = wait_for_status(
        sessions,
        job_id,
        JobStatus.SUCCEEDED,
    )

    assert 2 <= completed.attempt_count <= MAX_ATTEMPTS
    assert completed.error_code is None
    assert completed.error_message is None

    return JobStatus.SUCCEEDED


def execute_scenario(
    scenario: str,
    application: Celery,
    sessions: sessionmaker[Session],
    storage: LocalFileStorage,
) -> None:
    # Track persisted IDs even if publication raises an exception.
    created: list[UUID] = []
    deferred = scenario in {"retry", "exhausted"}

    def publish(job_id: UUID) -> None:
        created.append(job_id)

        if not deferred:
            publish_job(application, job_id)

    submission = JobSubmissionService(
        sessions,
        storage,
        publish,
    )

    filename, content = scenario_document(scenario)

    try:
        with BytesIO(content) as stream:
            job_id = submission.submit(filename, stream)

        if deferred:
            expected = run_retry_scenario(
                scenario,
                application,
                sessions,
                storage,
                job_id,
            )
        else:
            expected = (
                JobStatus.REJECTED if scenario == "rejected" else JobStatus.SUCCEEDED
            )

        verify_redis_result(
            application,
            str(job_id),
            job_id,
            expected,
        )

        job = wait_for_status(
            sessions,
            job_id,
            expected,
        )

        assert job.worker_name in {"worker-1", "worker-2"}
        assert job.finished_at is not None

        if expected == JobStatus.SUCCEEDED:
            verify_business_result(scenario, job, storage)

        if scenario == "rejected":
            assert job.error_code == "DOCUMENT_REJECTED"
            assert job.attempt_count == 1

        if scenario == "duplicate":
            verify_duplicate_delivery(
                application,
                sessions,
                job_id,
            )

    finally:
        for created_id in created:
            cleanup_job(
                sessions,
                storage,
                created_id,
            )


def main(scenario: str) -> None:
    engine = create_database_engine(DatabaseSettings())

    try:
        sessions = create_session_factory(engine)
        storage = LocalFileStorage(StorageSettings())

        with create_celery_app(CelerySettings()) as application:
            execute_scenario(
                scenario,
                application,
                sessions,
                storage,
            )

    finally:
        engine.dispose()


if __name__ == "__main__":
    main(sys.argv[1])
