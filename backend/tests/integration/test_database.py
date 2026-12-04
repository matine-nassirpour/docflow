from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.config import DatabaseSettings
from backend.domain.enums import DocumentType, JobStatus
from backend.infrastructure.database.models import Document, ProcessingJob
from backend.infrastructure.database.repositories import (
    DocumentRepository,
    JobRepository,
)
from backend.infrastructure.database.session import (
    create_database_engine,
    create_session_factory,
)

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session")
def database_engine() -> Iterator[Engine]:
    settings = DatabaseSettings()
    settings.db = "docflow_test"

    engine = create_database_engine(settings)

    try:
        backend_directory = Path(__file__).resolve().parents[2]

        alembic_config = Config(str(backend_directory / "alembic.ini"))

        with engine.begin() as connection:
            alembic_config.attributes["connection"] = connection
            command.upgrade(alembic_config, "head")
            command.check(alembic_config)

        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(database_engine: Engine) -> Iterator[Session]:
    session_factory = create_session_factory(database_engine)

    with database_engine.connect() as connection:
        transaction = connection.begin()

        try:
            with session_factory(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session
        finally:
            transaction.rollback()


def create_sample_document(session: Session) -> Document:
    repository = DocumentRepository(session)

    return repository.add(
        Document(
            original_filename="sample.pdf",
            storage_path=f"documents/{uuid4()}.pdf",
            document_type=DocumentType.PDF,
            mime_type="application/pdf",
            size_bytes=1024,
        )
    )


def test_document_persistence(db_session: Session) -> None:
    document = create_sample_document(db_session)
    document_id = document.id

    db_session.commit()
    db_session.expunge_all()

    repository = DocumentRepository(db_session)
    loaded = repository.get(document_id)

    assert loaded is not None
    assert loaded.id == document_id
    assert loaded.original_filename == "sample.pdf"
    assert loaded.document_type == DocumentType.PDF
    assert loaded.mime_type == "application/pdf"
    assert loaded.size_bytes == 1024
    assert loaded.created_at.utcoffset() == timedelta(0)


def test_processing_job_default_values(
    db_session: Session,
) -> None:
    document = create_sample_document(db_session)
    repository = JobRepository(db_session)

    job = repository.add(ProcessingJob(document_id=document.id))

    assert job.status == JobStatus.QUEUED
    assert job.attempt_count == 0
    assert job.parent_job_id is None
    assert job.celery_task_id is None
    assert job.result is None
    assert job.error_code is None
    assert job.error_message is None
    assert job.worker_name is None
    assert job.started_at is None
    assert job.finished_at is None
    assert job.duration_ms is None


def test_processing_job_update_and_result_persistence(
    db_session: Session,
) -> None:
    document = create_sample_document(db_session)
    repository = JobRepository(db_session)

    job = repository.add(ProcessingJob(document_id=document.id))

    job_id = job.id
    celery_task_id = uuid4()
    started_at = datetime.now(UTC)
    finished_at = started_at + timedelta(seconds=2)

    job.status = JobStatus.SUCCEEDED
    job.celery_task_id = celery_task_id
    job.attempt_count = 1
    job.worker_name = "worker-1"
    job.started_at = started_at
    job.finished_at = finished_at
    job.duration_ms = 2000
    job.result = {
        "page_count": 2,
        "metadata": {"title": "Sample document"},
        "text_preview": "Sample document content.",
    }

    db_session.commit()
    db_session.expunge_all()

    loaded = repository.get(job_id)

    assert loaded is not None
    assert loaded.status == JobStatus.SUCCEEDED
    assert loaded.celery_task_id == celery_task_id
    assert loaded.attempt_count == 1
    assert loaded.worker_name == "worker-1"
    assert loaded.started_at == started_at
    assert loaded.finished_at == finished_at
    assert loaded.duration_ms == 2000
    assert loaded.result == {
        "page_count": 2,
        "metadata": {"title": "Sample document"},
        "text_preview": "Sample document content.",
    }


def test_document_processing_history(
    db_session: Session,
) -> None:
    document = create_sample_document(db_session)
    other_document = create_sample_document(db_session)

    repository = JobRepository(db_session)

    original_job = repository.add(
        ProcessingJob(
            document_id=document.id,
            status=JobStatus.FAILED,
            error_code="PROCESSING_ERROR",
            error_message="Sample processing failure",
        )
    )

    retry_job = repository.add(
        ProcessingJob(
            document_id=document.id,
            parent_job_id=original_job.id,
        )
    )

    _ = repository.add(ProcessingJob(document_id=other_document.id))

    document_id = document.id
    original_job_id = original_job.id
    retry_job_id = retry_job.id

    db_session.commit()
    db_session.expunge_all()

    jobs = repository.list_for_document(document_id)

    assert len(jobs) == 2
    assert {job.id for job in jobs} == {
        original_job_id,
        retry_job_id,
    }

    loaded_retry = repository.get(retry_job_id)

    assert loaded_retry is not None
    assert loaded_retry.parent_job_id == original_job_id
    assert loaded_retry.status == JobStatus.QUEUED


def test_unknown_records_return_none(
    db_session: Session,
) -> None:
    document_repository = DocumentRepository(db_session)
    job_repository = JobRepository(db_session)

    assert document_repository.get(uuid4()) is None
    assert job_repository.get(uuid4()) is None
    assert job_repository.list_for_document(uuid4()) == []


def test_document_rejects_non_positive_size(
    db_session: Session,
) -> None:
    repository = DocumentRepository(db_session)

    document = Document(
        original_filename="empty.pdf",
        storage_path=f"documents/{uuid4()}.pdf",
        document_type=DocumentType.PDF,
        mime_type="application/pdf",
        size_bytes=0,
    )

    with pytest.raises(
        IntegrityError,
        match="ck_documents_size_positive",
    ):
        _ = repository.add(document)

    db_session.rollback()


def test_processing_job_requires_existing_document(
    db_session: Session,
) -> None:
    repository = JobRepository(db_session)

    job = ProcessingJob(document_id=uuid4())

    with pytest.raises(
        IntegrityError,
        match="fk_processing_jobs_document_id",
    ):
        _ = repository.add(job)

    db_session.rollback()


def test_processing_job_rejects_negative_attempt_count(
    db_session: Session,
) -> None:
    document = create_sample_document(db_session)
    repository = JobRepository(db_session)

    job = ProcessingJob(
        document_id=document.id,
        attempt_count=-1,
    )

    with pytest.raises(
        IntegrityError,
        match="ck_processing_jobs_attempt_count",
    ):
        _ = repository.add(job)

    db_session.rollback()


def test_transaction_rollback_removes_uncommitted_document(
    db_session: Session,
) -> None:
    document = create_sample_document(db_session)
    document_id = document.id

    db_session.rollback()

    repository = DocumentRepository(db_session)

    assert repository.get(document_id) is None
