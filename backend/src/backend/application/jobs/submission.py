from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import select

from backend.application.jobs.lifecycle import is_terminal
from backend.domain.enums import JobStatus
from backend.domain.exceptions import (
    InvalidJobStateError,
    JobNotFoundError,
    JobPublicationError,
)
from backend.infrastructure.database.models import Document, ProcessingJob
from backend.infrastructure.database.repositories import (
    DocumentRepository,
    JobRepository,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import BinaryIO
    from uuid import UUID

    from sqlalchemy.orm import Session, sessionmaker

    from backend.infrastructure.storage.local_storage import LocalFileStorage

logger = logging.getLogger(__name__)


class JobSubmissionService:
    """Create persistent document jobs and publish them after commit."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        storage: LocalFileStorage,
        publish: Callable[[UUID], None],
    ) -> None:
        self._sessions = sessions
        self._storage = storage
        self._publish = publish

    def submit(
        self,
        filename: str,
        stream: BinaryIO,
    ) -> UUID:
        """Store a document, persist its job and publish the task."""
        stored = self._storage.save(filename, stream)
        commit_started = False

        try:
            with self._sessions() as session:
                document = DocumentRepository(session).add(
                    Document(
                        original_filename=stored.original_filename,
                        storage_path=stored.storage_path,
                        document_type=stored.document_type,
                        mime_type=stored.mime_type,
                        size_bytes=stored.size_bytes,
                    )
                )

                job = self._create_job(session, document.id)
                job_id = job.id

                commit_started = True
                session.commit()

        except Exception:
            if not commit_started:
                self._cleanup_document(stored.storage_path)
            raise

        logger.info(
            "Document and job persisted",
            extra={
                "job_id": str(job_id),
                "job_status": JobStatus.QUEUED.value,
            },
        )

        self._dispatch(job_id)

        return job_id

    def retry_failed(self, parent_job_id: UUID) -> UUID:
        """Create one manual retry job per failed parent job."""
        with self._sessions.begin() as session:
            statement = (
                select(ProcessingJob)
                .where(ProcessingJob.id == parent_job_id)
                .with_for_update()
            )

            parent = session.scalar(statement)

            if parent is None:
                raise JobNotFoundError("Processing job not found")

            if parent.status != JobStatus.FAILED:
                raise InvalidJobStateError("Only failed jobs can be retried manually")

            existing = session.scalar(
                select(ProcessingJob)
                .where(ProcessingJob.parent_job_id == parent.id)
                .order_by(
                    ProcessingJob.created_at,
                    ProcessingJob.id,
                )
                .limit(1)
            )

            if existing is not None:
                logger.info(
                    "Existing retry job returned",
                    extra={
                        "job_id": str(existing.id),
                        "parent_job_id": str(parent_job_id),
                    },
                )

                return existing.id

            job = self._create_job(
                session,
                parent.document_id,
                parent_job_id=parent.id,
            )

            job_id = job.id

        logger.info(
            "Manual retry job persisted",
            extra={
                "job_id": str(job_id),
                "parent_job_id": str(parent_job_id),
                "job_status": JobStatus.QUEUED.value,
            },
        )

        self._dispatch(job_id)

        return job_id

    def republish(self, job_id: UUID) -> None:
        """Publish an existing non-terminal job again."""
        with self._sessions.begin() as session:
            job = JobRepository(session).get(job_id)

            if job is None:
                raise JobNotFoundError("Processing job not found")

            if is_terminal(job.status):
                raise InvalidJobStateError("Terminal jobs cannot be republished")

            if job.celery_task_id != job.id:
                raise InvalidJobStateError(
                    "Processing job has an invalid task identifier"
                )

        logger.info(
            "Job republication requested",
            extra={"job_id": str(job_id)},
        )

        self._dispatch(job_id)

    @staticmethod
    def _create_job(
        session: Session,
        document_id: UUID,
        parent_job_id: UUID | None = None,
    ) -> ProcessingJob:
        job_id = uuid4()

        return JobRepository(session).add(
            ProcessingJob(
                id=job_id,
                document_id=document_id,
                parent_job_id=parent_job_id,
                celery_task_id=job_id,
                status=JobStatus.QUEUED,
            )
        )

    def _dispatch(self, job_id: UUID) -> None:
        try:
            self._publish(job_id)

        except Exception as exc:
            logger.warning(
                "Job publication could not be confirmed",
                extra={
                    "job_id": str(job_id),
                    "error_type": type(exc).__name__,
                },
            )

            raise JobPublicationError(str(job_id)) from exc

    def _cleanup_document(self, storage_path: str) -> None:
        try:
            self._storage.delete(storage_path)
        except OSError:
            logger.exception("Failed to clean up an uncommitted document")
