from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from pypdf import PdfWriter
from sqlalchemy import delete

from backend.application.jobs.lifecycle import MAX_ATTEMPTS
from backend.application.jobs.processing import JobProcessingService
from backend.application.jobs.submission import JobSubmissionService
from backend.application.processing.models import PdfMetadata, PdfResult
from backend.application.processing.processor import DocumentProcessor
from backend.core.config import (
    DatabaseSettings,
    ProcessingSettings,
    StorageSettings,
)
from backend.domain.enums import JobStatus
from backend.domain.exceptions import (
    InvalidDocumentError,
    InvalidJobStateError,
    JobNotFoundError,
    JobPublicationError,
    RetryableJobError,
)
from backend.infrastructure.database.models import Document, ProcessingJob
from backend.infrastructure.database.repositories import DocumentRepository
from backend.infrastructure.database.session import (
    create_database_engine,
    create_session_factory,
)
from backend.infrastructure.storage.local_storage import LocalFileStorage

if TYPE_CHECKING:
    from collections.abc import Iterator
    from uuid import UUID

    from sqlalchemy import Engine
    from sqlalchemy.orm import Session, sessionmaker

    from backend.domain.enums import DocumentType

pytestmark = pytest.mark.integration


@dataclass(slots=True)
class Workflow:
    """Isolated document and job used by a lifecycle test."""

    engine: Engine
    sessions: sessionmaker[Session]
    storage: LocalFileStorage
    job_id: UUID
    document_id: UUID
    storage_path: str


def sample_result() -> PdfResult:
    return PdfResult(
        page_count=1,
        metadata=PdfMetadata(),
        text_preview="",
        text_preview_truncated=False,
    )


@pytest.fixture(scope="module")
def lifecycle_engine() -> Iterator[Engine]:
    settings = DatabaseSettings()
    settings.db = "docflow_test"

    engine = create_database_engine(settings)

    try:
        backend_path = Path(__file__).resolve().parents[2]
        config = Config(str(backend_path / "alembic.ini"))

        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

        yield engine

    finally:
        engine.dispose()


@pytest.fixture
def workflow(
    lifecycle_engine: Engine,
    tmp_path: Path,
) -> Iterator[Workflow]:
    sessions = create_session_factory(lifecycle_engine)

    storage = LocalFileStorage(StorageSettings(root_path=tmp_path))

    published: list[UUID] = []

    def publish(job_id: UUID) -> None:
        # A separate connection must already see the committed job.
        with sessions() as session:
            job = session.get(ProcessingJob, job_id)
            assert job is not None
            assert job.status == JobStatus.QUEUED
            assert session.get(Document, job.document_id) is not None

        published.append(job_id)

    submission = JobSubmissionService(
        sessions,
        storage,
        publish,
    )

    writer = PdfWriter()

    try:
        _ = writer.add_blank_page(width=595, height=842)

        with BytesIO() as stream:
            _ = writer.write(stream)
            _ = stream.seek(0)
            job_id = submission.submit("sample.pdf", stream)

    finally:
        writer.close()

    assert published == [job_id]

    with sessions() as session:
        job = session.get(ProcessingJob, job_id)
        assert job is not None

        document = session.get(Document, job.document_id)
        assert document is not None

        document_id = document.id
        storage_path = document.storage_path

    try:
        yield Workflow(
            engine=lifecycle_engine,
            sessions=sessions,
            storage=storage,
            job_id=job_id,
            document_id=document_id,
            storage_path=storage_path,
        )

    finally:
        with sessions.begin() as session:
            _ = session.execute(
                delete(ProcessingJob).where(ProcessingJob.document_id == document_id)
            )

            _ = session.execute(delete(Document).where(Document.id == document_id))


def load_job(workflow: Workflow) -> ProcessingJob:
    with workflow.sessions() as session:
        job = session.get(ProcessingJob, workflow.job_id)
        assert job is not None
        return job


def test_successful_document_processing(
    workflow: Workflow,
) -> None:
    storage_settings = StorageSettings(
        root_path=workflow.storage.get_path(workflow.storage_path).parent
    )

    processor = DocumentProcessor(
        ProcessingSettings(),
        storage_settings,
        workflow.storage,
    )

    service = JobProcessingService(
        workflow.engine,
        processor.process,
        "test-worker",
    )

    assert service.run(workflow.job_id) == JobStatus.SUCCEEDED

    job = load_job(workflow)

    assert job.attempt_count == 1
    assert job.worker_name == "test-worker"
    assert job.started_at is not None
    assert job.finished_at is not None
    assert job.duration_ms is not None
    assert job.duration_ms >= 0
    assert job.error_code is None
    assert job.result is not None
    assert job.result["page_count"] == 1


def test_business_rejection(
    workflow: Workflow,
) -> None:
    def reject(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        raise InvalidDocumentError("Invalid sample document")

    service = JobProcessingService(
        workflow.engine,
        reject,
        "test-worker",
    )

    assert service.run(workflow.job_id) == JobStatus.REJECTED

    job = load_job(workflow)

    assert job.attempt_count == 1
    assert job.error_code == "DOCUMENT_REJECTED"
    assert job.result is None


def test_permanent_storage_failure(
    workflow: Workflow,
) -> None:
    def fail(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        raise PermissionError("Simulated access failure")

    service = JobProcessingService(
        workflow.engine,
        fail,
        "test-worker",
    )

    assert service.run(workflow.job_id) == JobStatus.FAILED

    job = load_job(workflow)

    assert job.attempt_count == 1
    assert job.error_code == "STORAGE_ERROR"


def test_unexpected_processing_failure(
    workflow: Workflow,
) -> None:
    def fail(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        raise RuntimeError("Simulated internal failure")

    service = JobProcessingService(
        workflow.engine,
        fail,
        "test-worker",
    )

    assert service.run(workflow.job_id) == JobStatus.FAILED

    job = load_job(workflow)

    assert job.error_code == "PROCESSING_ERROR"
    assert job.result is None


def test_temporary_failure_then_success(
    workflow: Workflow,
) -> None:
    calls = 0

    def process(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        nonlocal calls
        calls += 1

        if calls == 1:
            raise FileNotFoundError("Temporary storage failure")

        return sample_result()

    service = JobProcessingService(
        workflow.engine,
        process,
        "test-worker",
    )

    with pytest.raises(RetryableJobError):
        _ = service.run(workflow.job_id)

    retrying = load_job(workflow)

    assert retrying.status == JobStatus.RETRYING
    assert retrying.attempt_count == 1
    assert retrying.finished_at is None

    assert service.run(workflow.job_id) == JobStatus.SUCCEEDED

    completed = load_job(workflow)

    assert completed.attempt_count == 2
    assert completed.error_code is None
    assert completed.error_message is None


def test_retry_budget_is_enforced(
    workflow: Workflow,
) -> None:
    def fail(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        raise FileNotFoundError("Persistent storage outage")

    service = JobProcessingService(
        workflow.engine,
        fail,
        "test-worker",
    )

    for _ in range(MAX_ATTEMPTS - 1):
        with pytest.raises(RetryableJobError):
            _ = service.run(workflow.job_id)

    assert service.run(workflow.job_id) == JobStatus.FAILED

    job = load_job(workflow)

    assert job.attempt_count == MAX_ATTEMPTS
    assert job.error_code == "ATTEMPTS_EXHAUSTED"

    # Duplicate delivery must not increment the attempt counter.
    assert service.run(workflow.job_id) == JobStatus.FAILED
    assert load_job(workflow).attempt_count == MAX_ATTEMPTS


def test_interrupted_processing_can_resume(
    workflow: Workflow,
) -> None:
    with workflow.sessions.begin() as session:
        job = session.get(ProcessingJob, workflow.job_id)
        assert job is not None

        job.status = JobStatus.PROCESSING
        job.attempt_count = 1
        job.worker_name = "previous-worker"
        job.started_at = datetime.now(UTC)

    def process(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        return sample_result()

    service = JobProcessingService(
        workflow.engine,
        process,
        "replacement-worker",
    )

    assert service.run(workflow.job_id) == JobStatus.SUCCEEDED

    job = load_job(workflow)

    assert job.attempt_count == 2
    assert job.worker_name == "replacement-worker"


def test_exhausted_interrupted_job_becomes_failed(
    workflow: Workflow,
) -> None:
    with workflow.sessions.begin() as session:
        job = session.get(ProcessingJob, workflow.job_id)
        assert job is not None

        job.status = JobStatus.PROCESSING
        job.attempt_count = MAX_ATTEMPTS

    def process(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        pytest.fail("Exhausted jobs must not be processed again")

    service = JobProcessingService(
        workflow.engine,
        process,
        "test-worker",
    )

    assert service.run(workflow.job_id) == JobStatus.FAILED

    job = load_job(workflow)

    assert job.attempt_count == MAX_ATTEMPTS
    assert job.error_code == "ATTEMPTS_EXHAUSTED"


def test_concurrent_duplicate_delivery(
    workflow: Workflow,
) -> None:
    entered = Event()
    release = Event()
    calls: list[str] = []

    def process(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        calls.append("processed")
        entered.set()

        if not release.wait(timeout=10):
            raise TimeoutError("Test synchronization timed out")

        return sample_result()

    first = JobProcessingService(
        workflow.engine,
        process,
        "worker-a",
    )

    second = JobProcessingService(
        workflow.engine,
        process,
        "worker-b",
    )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(
            first.run,
            workflow.job_id,
        )

        try:
            assert entered.wait(timeout=5)

            active = load_job(workflow)
            assert active.status == JobStatus.PROCESSING
            assert active.attempt_count == 1

            second_future = executor.submit(
                second.run,
                workflow.job_id,
            )

        finally:
            release.set()

        assert first_future.result(timeout=15) == JobStatus.SUCCEEDED
        assert second_future.result(timeout=15) == JobStatus.SUCCEEDED

    assert calls == ["processed"]
    assert load_job(workflow).attempt_count == 1


def test_unknown_job_is_rejected(workflow: Workflow) -> None:
    def process(
        _path: str,
        _document_type: DocumentType,
    ) -> PdfResult:
        pytest.fail("Unknown jobs must not be processed")

    service = JobProcessingService(
        workflow.engine,
        process,
        "test-worker",
    )

    with pytest.raises(JobNotFoundError):
        _ = service.run(uuid4())


def test_manual_retry_creates_one_child(
    workflow: Workflow,
) -> None:
    with workflow.sessions.begin() as session:
        parent = session.get(ProcessingJob, workflow.job_id)
        assert parent is not None

        parent.status = JobStatus.FAILED
        parent.attempt_count = MAX_ATTEMPTS

    published: list[UUID] = []

    service = JobSubmissionService(
        workflow.sessions,
        workflow.storage,
        published.append,
    )

    child_id = service.retry_failed(workflow.job_id)

    assert child_id != workflow.job_id
    assert service.retry_failed(workflow.job_id) == child_id
    assert published == [child_id]

    with workflow.sessions() as session:
        child = session.get(ProcessingJob, child_id)
        parent = session.get(ProcessingJob, workflow.job_id)

        assert child is not None
        assert parent is not None
        assert child.parent_job_id == parent.id
        assert child.document_id == parent.document_id
        assert child.status == JobStatus.QUEUED
        assert child.attempt_count == 0
        assert child.celery_task_id == child_id
        assert parent.status == JobStatus.FAILED


def test_invalid_manual_retry_is_rejected(
    workflow: Workflow,
) -> None:
    service = JobSubmissionService(
        workflow.sessions,
        workflow.storage,
        lambda _job_id: None,
    )

    with pytest.raises(InvalidJobStateError):
        _ = service.retry_failed(workflow.job_id)


def test_publication_failure_preserves_job(
    workflow: Workflow,
) -> None:
    def unavailable(_job_id: UUID) -> None:
        raise ConnectionError("Simulated broker outage")

    service = JobSubmissionService(
        workflow.sessions,
        workflow.storage,
        unavailable,
    )

    with pytest.raises(JobPublicationError):
        service.republish(workflow.job_id)

    job = load_job(workflow)

    assert job.status == JobStatus.QUEUED
    assert job.attempt_count == 0
    assert workflow.storage.get_path(workflow.storage_path).is_file()

    published: list[UUID] = []

    recovered = JobSubmissionService(
        workflow.sessions,
        workflow.storage,
        published.append,
    )

    recovered.republish(workflow.job_id)

    assert published == [workflow.job_id]


def test_insert_failure_cleans_up_new_file(
    workflow: Workflow,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(
        _repository: DocumentRepository,
        _document: Document,
    ) -> Document:
        raise RuntimeError("Simulated insert failure")

    monkeypatch.setattr(DocumentRepository, "add", fail)

    service = JobSubmissionService(
        workflow.sessions,
        workflow.storage,
        lambda _job_id: None,
    )

    root = workflow.storage.get_path(workflow.storage_path).parent

    before = set(root.iterdir())

    with pytest.raises(RuntimeError, match="Simulated insert failure"):
        _ = service.submit(
            "another.pdf",
            BytesIO(b"%PDF-1.7\nSample content"),
        )

    assert set(root.iterdir()) == before


def test_manual_retry_publication_failure_is_recoverable(
    workflow: Workflow,
) -> None:
    with workflow.sessions.begin() as session:
        parent = session.get(ProcessingJob, workflow.job_id)
        assert parent is not None
        parent.status = JobStatus.FAILED

    attempted: list[UUID] = []

    def unavailable(job_id: UUID) -> None:
        attempted.append(job_id)
        raise ConnectionError("Simulated broker outage")

    service = JobSubmissionService(
        workflow.sessions,
        workflow.storage,
        unavailable,
    )

    with pytest.raises(JobPublicationError) as caught:
        _ = service.retry_failed(workflow.job_id)

    assert len(attempted) == 1

    child_id = attempted[0]

    assert caught.value.job_id == str(child_id)

    with workflow.sessions() as session:
        child = session.get(ProcessingJob, child_id)

        assert child is not None
        assert child.status == JobStatus.QUEUED
        assert child.parent_job_id == workflow.job_id

    published: list[UUID] = []

    recovered = JobSubmissionService(
        workflow.sessions,
        workflow.storage,
        published.append,
    )

    assert recovered.retry_failed(workflow.job_id) == child_id

    recovered.republish(child_id)

    assert published == [child_id]
