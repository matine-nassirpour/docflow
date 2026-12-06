from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from backend.domain.enums import JobStatus
from backend.domain.exceptions import JobNotFoundError
from backend.infrastructure.database.models import Document, ProcessingJob

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.orm import Session, sessionmaker
    from sqlalchemy.sql.elements import ColumnElement

    from backend.domain.enums import DocumentType


@dataclass(frozen=True, slots=True)
class JobRecord:
    """A processing job with its associated document."""

    job: ProcessingJob
    document: Document


@dataclass(frozen=True, slots=True)
class JobSearch:
    """Job history search criteria."""

    page: int
    page_size: int
    status: JobStatus | None = None
    document_type: DocumentType | None = None
    search: str | None = None


@dataclass(frozen=True, slots=True)
class JobSearchResult:
    """Paginated job records and matching count."""

    items: list[JobRecord]
    total: int


@dataclass(frozen=True, slots=True)
class JobStatistics:
    """Aggregated persistent processing statistics."""

    counts: dict[JobStatus, int]
    total_documents: int
    average_duration_ms: float | None


class JobQueryService:
    """Read processing jobs and aggregated statistics."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
    ) -> None:
        self._sessions = sessions

    def get(self, job_id: UUID) -> JobRecord:
        """Return a job and its associated document."""
        statement = (
            select(ProcessingJob, Document)
            .join(
                Document,
                ProcessingJob.document_id == Document.id,
            )
            .where(ProcessingJob.id == job_id)
        )

        with self._sessions() as session:
            row = session.execute(statement).one_or_none()

            if row is None:
                raise JobNotFoundError("Processing job not found")

            job, document = row

            return JobRecord(job=job, document=document)

    def list(self, criteria: JobSearch) -> JobSearchResult:
        """Return matching jobs using offset-based pagination."""
        conditions = self._build_conditions(criteria)

        count_statement = (
            select(func.count(ProcessingJob.id))
            .select_from(ProcessingJob)
            .join(
                Document,
                ProcessingJob.document_id == Document.id,
            )
            .where(*conditions)
        )

        statement = (
            select(ProcessingJob, Document)
            .join(
                Document,
                ProcessingJob.document_id == Document.id,
            )
            .where(*conditions)
            .order_by(
                ProcessingJob.created_at.desc(),
                ProcessingJob.id.desc(),
            )
            .offset((criteria.page - 1) * criteria.page_size)
            .limit(criteria.page_size)
        )

        with self._sessions() as session:
            total = session.scalar(count_statement) or 0
            rows = session.execute(statement).all()

            items = [JobRecord(job=job, document=document) for job, document in rows]

        return JobSearchResult(
            items=items,
            total=total,
        )

    def stats(self) -> JobStatistics:
        """Aggregate job counts and successful processing durations."""
        counts_statement = select(
            ProcessingJob.status,
            func.count(ProcessingJob.id),
        ).group_by(ProcessingJob.status)

        duration_statement = select(func.avg(ProcessingJob.duration_ms)).where(
            ProcessingJob.status == JobStatus.SUCCEEDED
        )

        with self._sessions() as session:
            counts = dict(session.execute(counts_statement).all())

            total_documents = session.scalar(select(func.count(Document.id))) or 0

            average = session.scalar(duration_statement)

        return JobStatistics(
            counts=counts,
            total_documents=total_documents,
            average_duration_ms=(float(average) if average is not None else None),
        )

    @staticmethod
    def _build_conditions(
        criteria: JobSearch,
    ) -> list[ColumnElement[bool]]:
        conditions: list[ColumnElement[bool]] = []

        if criteria.status is not None:
            conditions.append(ProcessingJob.status == criteria.status)

        if criteria.document_type is not None:
            conditions.append(Document.document_type == criteria.document_type)

        if criteria.search is not None:
            conditions.append(
                Document.original_filename.icontains(
                    criteria.search,
                    autoescape=True,
                )
            )

        return conditions
