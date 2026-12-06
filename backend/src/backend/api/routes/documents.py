from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, UploadFile

from backend.api.dependencies import SubmissionDependency
from backend.api.schemas.errors import ErrorResponse
from backend.api.schemas.jobs import JobAccepted
from backend.domain.exceptions import InvalidFilenameError

router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)


def accepted_job(job_id: UUID) -> JobAccepted:
    """Build the public reference to an accepted processing job."""
    return JobAccepted(
        job_id=job_id,
        status_url=f"/api/v1/jobs/{job_id}",
    )


@router.post(
    "",
    status_code=202,
    summary="Upload and submit a document",
    description=(
        "Validate and store an XLSX, PDF, PNG or JPEG document, "
        "create a persistent processing job, and publish it "
        "for asynchronous execution."
    ),
    form_limits={
        "max_files": 1,
        "max_fields": 0,
    },
    responses={
        400: {
            "model": ErrorResponse,
            "description": "Invalid upload",
        },
        413: {
            "model": ErrorResponse,
            "description": "Upload or archive limit exceeded",
        },
        415: {
            "model": ErrorResponse,
            "description": "Unsupported document format",
        },
        422: {
            "model": ErrorResponse,
            "description": "Invalid document content or request",
        },
        503: {
            "model": ErrorResponse,
            "description": "Infrastructure or publication failure",
        },
    },
)
def upload_document(
    file: Annotated[
        UploadFile,
        File(description="XLSX, PDF, PNG or JPEG document"),
    ],
    submission: SubmissionDependency,
) -> JobAccepted:
    """Submit a document without waiting for processing completion."""
    if file.filename is None:
        raise InvalidFilenameError("Filename is required")

    job_id = submission.submit(
        file.filename,
        file.file,
    )

    return accepted_job(job_id)
