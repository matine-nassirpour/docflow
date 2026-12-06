from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.application.jobs.queries import (
    JobQueryService,
    JobSearch,
)
from backend.core.config import DatabaseSettings
from backend.domain.enums import DocumentType, JobStatus
from backend.domain.exceptions import JobNotFoundError
from backend.infrastructure.database.models import Document, ProcessingJob
from backend.infrastructure.database.session import create_database_engine

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    settings = DatabaseSettings()
    settings.db = "docflow_test"

    database_engine = create_database_engine(settings)

    try:
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))

        with database_engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

        yield database_engine

    finally:
        database_engine.dispose()


@pytest.fixture
def sessions(
    engine: Engine,
) -> Iterator[sessionmaker[Session]]:
    with engine.connect() as connection:
        transaction = connection.begin()

        try:
            yield sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
        finally:
            transaction.rollback()


def add_job(
    session: Session,
    filename: str,
    document_type: DocumentType,
    status: JobStatus,
    *,
    duration_ms: int | None = None,
) -> ProcessingJob:
    document_id = uuid4()

    document = Document(
        id=document_id,
        original_filename=filename,
        storage_path=f"{document_id}.pdf",
        document_type=document_type,
        mime_type="application/pdf",
        size_bytes=100,
    )

    session.add(document)
    session.flush()

    job = ProcessingJob(
        document_id=document.id,
        status=status,
        duration_ms=duration_ms,
    )

    session.add(job)
    session.flush()

    return job


@pytest.fixture
def sample_jobs(
    sessions: sessionmaker[Session],
) -> list[ProcessingJob]:
    with sessions.begin() as session:
        jobs = [
            add_job(
                session,
                "Sales.xlsx",
                DocumentType.EXCEL,
                JobStatus.SUCCEEDED,
                duration_ms=100,
            ),
            add_job(
                session,
                "Report.pdf",
                DocumentType.PDF,
                JobStatus.SUCCEEDED,
                duration_ms=300,
            ),
            add_job(
                session,
                "Sales.pdf",
                DocumentType.PDF,
                JobStatus.FAILED,
            ),
            add_job(
                session,
                "Photo.png",
                DocumentType.IMAGE,
                JobStatus.QUEUED,
            ),
        ]

        now = datetime.now(UTC)

        for index, job in enumerate(jobs):
            job.created_at = now + timedelta(seconds=index)

    return jobs


def test_get_job(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
) -> None:
    queries = JobQueryService(sessions)

    result = queries.get(sample_jobs[0].id)

    assert result.job.id == sample_jobs[0].id
    assert result.document.original_filename == ("Sales.xlsx")


def test_unknown_job(
    sessions: sessionmaker[Session],
) -> None:
    queries = JobQueryService(sessions)

    with pytest.raises(JobNotFoundError):
        _ = queries.get(uuid4())


def test_job_pagination(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
) -> None:
    queries = JobQueryService(sessions)

    first = queries.list(JobSearch(page=1, page_size=2))

    second = queries.list(JobSearch(page=2, page_size=2))

    assert first.total == 4
    assert second.total == 4

    assert [record.job.id for record in first.items] == [
        sample_jobs[3].id,
        sample_jobs[2].id,
    ]

    assert [record.job.id for record in second.items] == [
        sample_jobs[1].id,
        sample_jobs[0].id,
    ]


def test_page_beyond_last_is_empty(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
) -> None:
    queries = JobQueryService(sessions)

    page = queries.list(JobSearch(page=3, page_size=2))

    assert page.total == len(sample_jobs)
    assert page.items == []


def test_filter_by_status(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
) -> None:
    queries = JobQueryService(sessions)

    result = queries.list(
        JobSearch(
            page=1,
            page_size=20,
            status=JobStatus.SUCCEEDED,
        )
    )

    assert result.total == 2

    assert {record.job.id for record in result.items} == {
        sample_jobs[0].id,
        sample_jobs[1].id,
    }


def test_filter_by_document_type(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
) -> None:
    queries = JobQueryService(sessions)

    result = queries.list(
        JobSearch(
            page=1,
            page_size=20,
            document_type=DocumentType.PDF,
        )
    )

    assert result.total == 2

    assert {record.job.id for record in result.items} == {
        sample_jobs[1].id,
        sample_jobs[2].id,
    }


def test_case_insensitive_filename_search(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
) -> None:
    queries = JobQueryService(sessions)

    result = queries.list(
        JobSearch(
            page=1,
            page_size=20,
            search="sAlEs",
        )
    )

    assert result.total == 2

    assert {record.job.id for record in result.items} == {
        sample_jobs[0].id,
        sample_jobs[2].id,
    }


def test_combined_filters(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
) -> None:
    result = JobQueryService(sessions).list(
        JobSearch(
            page=1,
            page_size=20,
            status=JobStatus.SUCCEEDED,
            document_type=DocumentType.EXCEL,
            search="sales",
        )
    )

    assert result.total == 1
    assert result.items[0].job.id == sample_jobs[0].id


@pytest.mark.parametrize("search", ["%", "_"])
def test_search_wildcards_are_literal(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
    search: str,
) -> None:
    assert sample_jobs

    result = JobQueryService(sessions).list(
        JobSearch(
            page=1,
            page_size=20,
            search=search,
        )
    )

    assert result.total == 0
    assert result.items == []


def test_job_statistics(
    sessions: sessionmaker[Session],
    sample_jobs: list[ProcessingJob],
) -> None:
    statistics = JobQueryService(sessions).stats()

    assert sum(statistics.counts.values()) == len(sample_jobs)

    assert statistics.counts[JobStatus.SUCCEEDED] == 2
    assert statistics.counts[JobStatus.FAILED] == 1
    assert statistics.counts[JobStatus.QUEUED] == 1

    assert statistics.total_documents == 4
    assert statistics.average_duration_ms == 200.0


def test_empty_statistics(
    sessions: sessionmaker[Session],
) -> None:
    statistics = JobQueryService(sessions).stats()

    assert statistics.counts == {}
    assert statistics.total_documents == 0
    assert statistics.average_duration_ms is None
