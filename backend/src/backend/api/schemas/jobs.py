from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.application.processing.models import (
    ExcelResult,
    ImageResult,
    PdfResult,
)
from backend.domain.enums import DocumentType, JobStatus

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20
MAX_SEARCH_LENGTH = 255

type JobResult = Annotated[
    ExcelResult | PdfResult | ImageResult,
    Field(discriminator="document_type"),
]


class JobAccepted(BaseModel):
    """Reference to an accepted asynchronous processing job."""

    job_id: UUID
    status_url: str


class DocumentResponse(BaseModel):
    """Public document metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    original_filename: str
    document_type: DocumentType
    mime_type: str
    size_bytes: int
    created_at: datetime


class JobSummary(BaseModel):
    """Summary displayed in the job history."""

    id: UUID
    parent_job_id: UUID | None
    status: JobStatus
    attempt_count: int
    worker_name: str | None

    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None

    document: DocumentResponse


class JobDetail(JobSummary):
    """Complete processing job including its business outcome."""

    celery_task_id: UUID | None
    result: JobResult | None
    error_code: str | None
    error_message: str | None
    thumbnail_url: str | None


class JobFilters(BaseModel):
    """Pagination and filtering parameters."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(
        default=DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE,
    )

    status: JobStatus | None = None
    document_type: DocumentType | None = None

    search: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_SEARCH_LENGTH,
    )


class JobPage(BaseModel):
    """Paginated processing job history."""

    items: list[JobSummary]
    page: int
    page_size: int
    total: int
    total_pages: int


class JobStats(BaseModel):
    """Persistent processing statistics."""

    total_jobs: int

    queued: int
    processing: int
    retrying: int
    succeeded: int
    failed: int
    rejected: int

    total_documents: int
    average_duration_ms: float | None
    success_rate: float
