from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter
from typing import TYPE_CHECKING

from pydantic import JsonValue, TypeAdapter

from backend.application.jobs.lifecycle import (
    MAX_ATTEMPTS,
    is_terminal,
    is_transient_io_error,
)
from backend.domain.enums import JobStatus
from backend.domain.exceptions import (
    DocumentValidationError,
    JobNotFoundError,
    RetryableJobError,
)
from backend.infrastructure.database.locks import locked_job_session
from backend.infrastructure.database.repositories import (
    DocumentRepository,
    JobRepository,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from uuid import UUID

    from sqlalchemy import Engine
    from sqlalchemy.orm import Session

    from backend.application.processing.models import ProcessingResult
    from backend.domain.enums import DocumentType
    from backend.infrastructure.database.models import (
        Document,
        ProcessingJob,
    )

logger = logging.getLogger(__name__)

MAX_DURATION_MS = 2_147_483_647

RESULT_ADAPTER: TypeAdapter[dict[str, JsonValue]] = TypeAdapter(dict[str, JsonValue])


@dataclass(frozen=True, slots=True)
class JobOutcome:
    """Result of one processing attempt."""

    status: JobStatus
    result: dict[str, JsonValue] | None = None
    error_code: str | None = None
    error_message: str | None = None


class JobProcessingService:
    """Execute processing jobs with persistent lifecycle management."""

    def __init__(
        self,
        engine: Engine,
        process_document: Callable[
            [str, DocumentType],
            ProcessingResult,
        ],
        worker_name: str,
    ) -> None:
        self._engine = engine
        self._process_document = process_document
        self._worker_name = worker_name

    def run(self, job_id: UUID) -> JobStatus:
        """Execute one job attempt or return its existing final status."""
        with locked_job_session(self._engine, job_id) as session:
            with session.begin():
                job, document = self._claim(session, job_id)

            if document is None:
                logger.info(
                    "Job resolved without new processing attempt",
                    extra={
                        "job_id": str(job.id),
                        "job_status": job.status.value,
                        "attempt_count": job.attempt_count,
                        "error_code": job.error_code,
                    },
                )

                return job.status

            logger.info(
                "Job attempt claimed",
                extra={
                    "job_id": str(job.id),
                    "document_id": str(document.id),
                    "job_status": job.status.value,
                    "attempt_count": job.attempt_count,
                },
            )

            started = perf_counter()

            outcome = self._execute(document, job)

            with session.begin():
                self._apply_outcome(job, outcome)

            duration_ms = round(
                (perf_counter() - started) * 1000,
                3,
            )

            logger.log(
                logging.INFO
                if outcome.status == JobStatus.SUCCEEDED
                else logging.WARNING,
                "Job outcome persisted",
                extra={
                    "job_id": str(job.id),
                    "document_id": str(document.id),
                    "job_status": outcome.status.value,
                    "attempt_count": job.attempt_count,
                    "duration_ms": duration_ms,
                    "error_code": outcome.error_code,
                },
            )

            if outcome.status == JobStatus.RETRYING:
                raise RetryableJobError("Temporary document processing failure")

            return outcome.status

    def _claim(
        self,
        session: Session,
        job_id: UUID,
    ) -> tuple[ProcessingJob, Document | None]:
        """Claim a job while holding its exclusive advisory lock."""
        job = JobRepository(session).get(job_id)

        if job is None:
            raise JobNotFoundError("Processing job not found")

        if is_terminal(job.status):
            return job, None

        if job.attempt_count >= MAX_ATTEMPTS:
            self._apply_outcome(
                job,
                JobOutcome(
                    status=JobStatus.FAILED,
                    error_code="ATTEMPTS_EXHAUSTED",
                    error_message="Maximum processing attempts reached",
                ),
            )

            return job, None

        document = DocumentRepository(session).get(job.document_id)

        if document is None:
            raise JobNotFoundError("Job document not found")

        job.status = JobStatus.PROCESSING
        job.attempt_count += 1
        job.worker_name = self._worker_name

        job.started_at = datetime.now(UTC)
        job.finished_at = None
        job.duration_ms = None

        job.result = None
        job.error_code = None
        job.error_message = None

        return job, document

    def _execute(
        self,
        document: Document,
        job: ProcessingJob,
    ) -> JobOutcome:
        """Execute the processor and classify its outcome."""
        try:
            result = self._process_document(
                document.storage_path,
                document.document_type,
            )

            payload = RESULT_ADAPTER.validate_python(result.model_dump(mode="json"))

        except DocumentValidationError as exc:
            return JobOutcome(
                status=JobStatus.REJECTED,
                error_code="DOCUMENT_REJECTED",
                error_message=str(exc)[:500],
            )

        except OSError as exc:
            return self._handle_io_error(
                exc,
                job.attempt_count,
            )

        except Exception:
            logger.exception(
                "Unexpected document processing failure",
                extra={"job_id": str(job.id)},
            )

            return JobOutcome(
                status=JobStatus.FAILED,
                error_code="PROCESSING_ERROR",
                error_message="Unexpected document processing failure",
            )

        else:
            return JobOutcome(
                status=JobStatus.SUCCEEDED,
                result=payload,
            )

    @staticmethod
    def _handle_io_error(
        error: OSError,
        attempt_count: int,
    ) -> JobOutcome:
        if not is_transient_io_error(error):
            return JobOutcome(
                status=JobStatus.FAILED,
                error_code="STORAGE_ERROR",
                error_message="Document storage operation failed",
            )

        if attempt_count >= MAX_ATTEMPTS:
            return JobOutcome(
                status=JobStatus.FAILED,
                error_code="ATTEMPTS_EXHAUSTED",
                error_message="Maximum processing attempts reached",
            )

        return JobOutcome(
            status=JobStatus.RETRYING,
            error_code="STORAGE_UNAVAILABLE",
            error_message="Document storage temporarily unavailable",
        )

    @staticmethod
    def _apply_outcome(
        job: ProcessingJob,
        outcome: JobOutcome,
    ) -> None:
        job.status = outcome.status
        job.result = outcome.result
        job.error_code = outcome.error_code
        job.error_message = outcome.error_message

        if is_terminal(outcome.status):
            now = datetime.now(UTC)
            job.finished_at = now

            if job.started_at is not None:
                elapsed_ms = int((now - job.started_at).total_seconds() * 1000)

                job.duration_ms = min(
                    max(0, elapsed_ms),
                    MAX_DURATION_MS,
                )
