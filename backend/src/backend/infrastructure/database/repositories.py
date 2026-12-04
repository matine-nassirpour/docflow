from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.infrastructure.database.models import Document, ProcessingJob


class DocumentRepository:
    """Persistence operations for documents."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, document: Document) -> Document:
        """Add a document to the current transaction."""
        self._session.add(document)
        self._session.flush()
        return document

    def get(self, document_id: UUID) -> Document | None:
        """Retrieve a document by its identifier."""
        return self._session.get(Document, document_id)


class JobRepository:
    """Persistence operations for processing jobs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, job: ProcessingJob) -> ProcessingJob:
        """Add a processing job to the current transaction."""
        self._session.add(job)
        self._session.flush()
        return job

    def get(self, job_id: UUID) -> ProcessingJob | None:
        """Retrieve a processing job by its identifier."""
        return self._session.get(ProcessingJob, job_id)

    def list_for_document(
        self,
        document_id: UUID,
    ) -> list[ProcessingJob]:
        """Retrieve the processing history of a document."""
        statement = (
            select(ProcessingJob)
            .where(ProcessingJob.document_id == document_id)
            .order_by(
                ProcessingJob.created_at.desc(),
                ProcessingJob.id.desc(),
            )
        )

        return list(self._session.scalars(statement))
