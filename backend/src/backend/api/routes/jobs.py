from math import ceil
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from backend.api.dependencies import (
    QueryDependency,
    StorageDependency,
    SubmissionDependency,
)
from backend.api.errors import ThumbnailNotFoundError
from backend.api.routes.documents import accepted_job
from backend.api.schemas.errors import ErrorResponse
from backend.api.schemas.jobs import (
    DocumentResponse,
    JobAccepted,
    JobDetail,
    JobFilters,
    JobPage,
    JobStats,
    JobSummary,
)
from backend.application.jobs.queries import JobRecord, JobSearch
from backend.application.processing.models import ImageResult
from backend.domain.enums import JobStatus

router = APIRouter(
    prefix="/jobs",
    tags=["Jobs"],
    responses={
        404: {
            "model": ErrorResponse,
            "description": "Resource not found",
        },
        422: {
            "model": ErrorResponse,
            "description": "Invalid request",
        },
        503: {
            "model": ErrorResponse,
            "description": "Infrastructure unavailable",
        },
    },
)


def build_summary(record: JobRecord) -> JobSummary:
    """Convert a persistent job into its public summary."""
    job = record.job

    return JobSummary(
        id=job.id,
        parent_job_id=job.parent_job_id,
        status=job.status,
        attempt_count=job.attempt_count,
        worker_name=job.worker_name,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        duration_ms=job.duration_ms,
        document=DocumentResponse.model_validate(record.document),
    )


def build_detail(record: JobRecord) -> JobDetail:
    """Convert a persistent job into its complete API representation."""
    summary = build_summary(record)
    job = record.job

    detail = JobDetail.model_validate(
        {
            **summary.model_dump(),
            "celery_task_id": job.celery_task_id,
            "result": job.result,
            "error_code": job.error_code,
            "error_message": job.error_message,
            "thumbnail_url": None,
        }
    )

    if detail.status == JobStatus.SUCCEEDED and isinstance(detail.result, ImageResult):
        detail.thumbnail_url = f"/api/v1/jobs/{detail.id}/thumbnail"

    return detail


@router.get(
    "",
    summary="List processing jobs",
    description=(
        "Return paginated job history with optional status, "
        "document type and filename filters."
    ),
)
def list_jobs(
    filters: Annotated[JobFilters, Query()],
    queries: QueryDependency,
) -> JobPage:
    result = queries.list(
        JobSearch(
            page=filters.page,
            page_size=filters.page_size,
            status=filters.status,
            document_type=filters.document_type,
            search=filters.search,
        )
    )

    return JobPage(
        items=[build_summary(record) for record in result.items],
        page=filters.page,
        page_size=filters.page_size,
        total=result.total,
        total_pages=ceil(result.total / filters.page_size),
    )


@router.get(
    "/stats",
    summary="Get dashboard statistics",
    description=("Aggregate persistent processing job statistics from PostgreSQL."),
)
def get_job_stats(
    queries: QueryDependency,
) -> JobStats:
    statistics = queries.stats()
    counts = statistics.counts

    succeeded = counts.get(JobStatus.SUCCEEDED, 0)
    failed = counts.get(JobStatus.FAILED, 0)
    rejected = counts.get(JobStatus.REJECTED, 0)

    terminal = succeeded + failed + rejected

    return JobStats(
        total_jobs=sum(counts.values()),
        queued=counts.get(JobStatus.QUEUED, 0),
        processing=counts.get(JobStatus.PROCESSING, 0),
        retrying=counts.get(JobStatus.RETRYING, 0),
        succeeded=succeeded,
        failed=failed,
        rejected=rejected,
        total_documents=statistics.total_documents,
        average_duration_ms=statistics.average_duration_ms,
        success_rate=(round(succeeded / terminal * 100, 2) if terminal else 0.0),
    )


@router.get(
    "/{job_id}",
    summary="Get processing job details",
)
def get_job(
    job_id: UUID,
    queries: QueryDependency,
) -> JobDetail:
    return build_detail(queries.get(job_id))


@router.post(
    "/{job_id}/retry",
    status_code=202,
    summary="Retry a failed processing job",
    description=(
        "Create a new processing job linked to the failed parent. "
        "Repeated requests return the existing direct child."
    ),
    responses={
        409: {
            "model": ErrorResponse,
            "description": "Job cannot be retried",
        },
    },
)
def retry_job(
    job_id: UUID,
    submission: SubmissionDependency,
) -> JobAccepted:
    child_id = submission.retry_failed(job_id)

    return accepted_job(child_id)


@router.post(
    "/{job_id}/republish",
    status_code=202,
    summary="Republish an existing processing job",
    description=(
        "Republish a non-terminal job without creating "
        "a new document or processing job."
    ),
    responses={
        409: {
            "model": ErrorResponse,
            "description": "Job cannot be republished",
        },
    },
)
def republish_job(
    job_id: UUID,
    submission: SubmissionDependency,
) -> JobAccepted:
    submission.republish(job_id)

    return accepted_job(job_id)


@router.get(
    "/{job_id}/thumbnail",
    summary="Get the generated image thumbnail",
    response_class=FileResponse,
    responses={
        200: {
            "content": {"image/png": {}},
            "description": "Generated PNG thumbnail",
        },
    },
)
def get_thumbnail(
    job_id: UUID,
    queries: QueryDependency,
    storage: StorageDependency,
) -> FileResponse:
    detail = build_detail(queries.get(job_id))

    if detail.status != JobStatus.SUCCEEDED or not isinstance(
        detail.result, ImageResult
    ):
        raise ThumbnailNotFoundError

    path = storage.get_thumbnail_path(detail.result.thumbnail_storage_path)

    if not path.is_file():
        raise ThumbnailNotFoundError

    return FileResponse(
        path=path,
        media_type="image/png",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
