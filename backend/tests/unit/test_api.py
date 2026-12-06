from collections.abc import AsyncGenerator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import create_autospec
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.dependencies import (
    get_query_service,
    get_storage,
    get_submission_service,
)
from backend.application.jobs.queries import (
    JobQueryService,
    JobRecord,
    JobSearch,
    JobSearchResult,
    JobStatistics,
)
from backend.application.jobs.submission import JobSubmissionService
from backend.core.config import StorageSettings
from backend.domain.enums import DocumentType, JobStatus
from backend.domain.exceptions import (
    ArchiveLimitExceededError,
    EmptyFileError,
    FileTooLargeError,
    InvalidFileContentError,
    InvalidFilenameError,
    InvalidJobStateError,
    JobNotFoundError,
    JobPublicationError,
    UnsupportedFileTypeError,
)
from backend.infrastructure.database.models import Document, ProcessingJob
from backend.infrastructure.storage.local_storage import LocalFileStorage
from backend.main import create_app

pytestmark = pytest.mark.unit

JOB_ID = UUID("550e8400-e29b-41d4-a716-446655440000")
DOCUMENT_ID = UUID("550e8400-e29b-41d4-a716-446655440001")
CHILD_ID = UUID("550e8400-e29b-41d4-a716-446655440002")


@asynccontextmanager
async def empty_lifespan(
    _application: FastAPI,
) -> AsyncGenerator[None]:
    yield


def sample_record(
    status: JobStatus = JobStatus.QUEUED,
) -> JobRecord:
    now = datetime.now(UTC)

    document = Document(
        id=DOCUMENT_ID,
        original_filename="sample.pdf",
        document_type=DocumentType.PDF,
        storage_path=f"{DOCUMENT_ID}.pdf",
        mime_type="application/pdf",
        size_bytes=1024,
        created_at=now,
    )

    job = ProcessingJob(
        id=JOB_ID,
        document_id=DOCUMENT_ID,
        celery_task_id=JOB_ID,
        status=status,
        attempt_count=0,
        created_at=now,
    )

    return JobRecord(
        job=job,
        document=document,
    )


@pytest.fixture
def application(tmp_path: Path) -> FastAPI:
    app = create_app(app_lifespan=empty_lifespan)

    submission = create_autospec(
        JobSubmissionService,
        instance=True,
        spec_set=True,
    )

    submission.submit.return_value = JOB_ID
    submission.retry_failed.return_value = CHILD_ID
    submission.republish.return_value = None

    queries = create_autospec(
        JobQueryService,
        instance=True,
        spec_set=True,
    )

    queries.get.return_value = sample_record()

    queries.list.return_value = JobSearchResult(
        items=[sample_record()],
        total=1,
    )

    queries.stats.return_value = JobStatistics(
        counts={
            JobStatus.QUEUED: 2,
            JobStatus.SUCCEEDED: 6,
            JobStatus.FAILED: 1,
            JobStatus.REJECTED: 1,
        },
        total_documents=9,
        average_duration_ms=125.5,
    )

    storage = LocalFileStorage(StorageSettings(root_path=tmp_path))

    app.dependency_overrides[get_submission_service] = lambda: submission

    app.dependency_overrides[get_query_service] = lambda: queries

    app.dependency_overrides[get_storage] = lambda: storage

    return app


@pytest.fixture
def client(
    application: FastAPI,
) -> Iterator[TestClient]:
    with TestClient(
        application,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client


def test_upload_returns_accepted(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/documents",
        files={
            "file": (
                "sample.pdf",
                b"%PDF-1.7\nSample content",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 202
    assert response.json() == {
        "job_id": str(JOB_ID),
        "status_url": f"/api/v1/jobs/{JOB_ID}",
    }


def test_upload_requires_file(
    client: TestClient,
) -> None:
    response = client.post("/api/v1/documents")

    assert response.status_code == 422
    assert response.json()["code"] == "REQUEST_VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("error", "status_code", "code"),
    [
        (
            InvalidFilenameError("Invalid filename"),
            400,
            "INVALID_FILENAME",
        ),
        (
            EmptyFileError("Empty file"),
            400,
            "EMPTY_FILE",
        ),
        (
            FileTooLargeError("Too large"),
            413,
            "FILE_TOO_LARGE",
        ),
        (
            ArchiveLimitExceededError("Archive too large"),
            413,
            "ARCHIVE_LIMIT_EXCEEDED",
        ),
        (
            UnsupportedFileTypeError("Unsupported format"),
            415,
            "UNSUPPORTED_FILE_TYPE",
        ),
        (
            InvalidFileContentError("Invalid content"),
            422,
            "INVALID_FILE_CONTENT",
        ),
    ],
)
def test_upload_validation_errors(
    application: FastAPI,
    client: TestClient,
    error: Exception,
    status_code: int,
    code: str,
) -> None:
    submission = create_autospec(
        JobSubmissionService,
        instance=True,
    )
    submission.submit.side_effect = error

    application.dependency_overrides[get_submission_service] = lambda: submission

    response = client.post(
        "/api/v1/documents",
        files={
            "file": (
                "sample.pdf",
                b"content",
                "application/pdf",
            )
        },
    )

    assert response.status_code == status_code
    assert response.json()["code"] == code


def test_job_publication_error_preserves_job_id(
    application: FastAPI,
    client: TestClient,
) -> None:
    submission = create_autospec(
        JobSubmissionService,
        instance=True,
    )

    submission.submit.side_effect = JobPublicationError(str(JOB_ID))

    application.dependency_overrides[get_submission_service] = lambda: submission

    response = client.post(
        "/api/v1/documents",
        files={"file": ("sample.pdf", b"content")},
    )

    assert response.status_code == 503
    assert response.json()["code"] == "JOB_PUBLICATION_UNCONFIRMED"
    assert response.json()["job_id"] == str(JOB_ID)


def test_job_list_returns_page(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/jobs")

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 1
    assert payload["page"] == 1
    assert payload["page_size"] == 20
    assert payload["total_pages"] == 1

    item = payload["items"][0]

    assert item["id"] == str(JOB_ID)
    assert item["status"] == "QUEUED"
    assert "result" not in item
    assert "storage_path" not in item["document"]


def test_job_filters_are_forwarded(
    application: FastAPI,
    client: TestClient,
) -> None:
    queries = create_autospec(
        JobQueryService,
        instance=True,
    )

    queries.list.return_value = JobSearchResult(
        items=[],
        total=0,
    )

    application.dependency_overrides[get_query_service] = lambda: queries

    response = client.get(
        "/api/v1/jobs",
        params={
            "page": 2,
            "page_size": 10,
            "status": "SUCCEEDED",
            "document_type": "PDF",
            "search": "report",
        },
    )

    assert response.status_code == 200

    queries.list.assert_called_once_with(
        JobSearch(
            page=2,
            page_size=10,
            status=JobStatus.SUCCEEDED,
            document_type=DocumentType.PDF,
            search="report",
        )
    )


@pytest.mark.parametrize(
    "query",
    [
        "page=0",
        "page_size=0",
        "page_size=101",
        "status=INVALID",
        "document_type=INVALID",
        "unknown=value",
    ],
)
def test_invalid_job_filters(
    client: TestClient,
    query: str,
) -> None:
    response = client.get(f"/api/v1/jobs?{query}")

    assert response.status_code == 422


def test_job_details(
    client: TestClient,
) -> None:
    response = client.get(f"/api/v1/jobs/{JOB_ID}")

    assert response.status_code == 200

    payload = response.json()

    assert payload["id"] == str(JOB_ID)
    assert payload["celery_task_id"] == str(JOB_ID)
    assert payload["result"] is None
    assert payload["thumbnail_url"] is None


def test_unknown_job(
    application: FastAPI,
    client: TestClient,
) -> None:
    queries = create_autospec(
        JobQueryService,
        instance=True,
    )

    queries.get.side_effect = JobNotFoundError

    application.dependency_overrides[get_query_service] = lambda: queries

    response = client.get(f"/api/v1/jobs/{JOB_ID}")

    assert response.status_code == 404
    assert response.json()["code"] == "JOB_NOT_FOUND"


def test_invalid_job_uuid(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/jobs/not-a-uuid")

    assert response.status_code == 422


def test_dashboard_statistics(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/jobs/stats")

    assert response.status_code == 200

    payload = response.json()

    assert payload["total_jobs"] == 10
    assert payload["total_documents"] == 9
    assert payload["succeeded"] == 6
    assert payload["queued"] == 2
    assert payload["processing"] == 0
    assert payload["retrying"] == 0
    assert payload["success_rate"] == 75.0
    assert payload["average_duration_ms"] == 125.5


def test_empty_dashboard_statistics(
    application: FastAPI,
    client: TestClient,
) -> None:
    queries = create_autospec(
        JobQueryService,
        instance=True,
    )

    queries.stats.return_value = JobStatistics(
        counts={},
        total_documents=0,
        average_duration_ms=None,
    )

    application.dependency_overrides[get_query_service] = lambda: queries

    response = client.get("/api/v1/jobs/stats")

    assert response.status_code == 200
    assert response.json()["total_jobs"] == 0
    assert response.json()["success_rate"] == 0.0
    assert response.json()["average_duration_ms"] is None


def test_manual_retry(
    client: TestClient,
) -> None:
    response = client.post(f"/api/v1/jobs/{JOB_ID}/retry")

    assert response.status_code == 202
    assert response.json()["job_id"] == str(CHILD_ID)


def test_republish(
    client: TestClient,
) -> None:
    response = client.post(f"/api/v1/jobs/{JOB_ID}/republish")

    assert response.status_code == 202
    assert response.json()["job_id"] == str(JOB_ID)


def test_invalid_retry_state(
    application: FastAPI,
    client: TestClient,
) -> None:
    submission = create_autospec(
        JobSubmissionService,
        instance=True,
    )

    submission.retry_failed.side_effect = InvalidJobStateError("Job cannot be retried")

    application.dependency_overrides[get_submission_service] = lambda: submission

    response = client.post(f"/api/v1/jobs/{JOB_ID}/retry")

    assert response.status_code == 409
    assert response.json()["code"] == "INVALID_JOB_STATE"


def test_thumbnail_unavailable(
    client: TestClient,
) -> None:
    response = client.get(f"/api/v1/jobs/{JOB_ID}/thumbnail")

    assert response.status_code == 404
    assert response.json()["code"] == "THUMBNAIL_NOT_FOUND"


def test_unexpected_error_is_sanitized(
    application: FastAPI,
    client: TestClient,
) -> None:
    queries = create_autospec(
        JobQueryService,
        instance=True,
    )

    queries.get.side_effect = RuntimeError("Private internal diagnostic information")

    application.dependency_overrides[get_query_service] = lambda: queries

    response = client.get(f"/api/v1/jobs/{JOB_ID}")

    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "Private internal" not in response.text


def test_openapi_exposes_business_endpoints(
    client: TestClient,
) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/api/v1/documents" in paths
    assert "/api/v1/jobs" in paths
    assert "/api/v1/jobs/stats" in paths
    assert "/api/v1/jobs/{job_id}" in paths
    assert "/api/v1/jobs/{job_id}/retry" in paths
    assert "/api/v1/jobs/{job_id}/republish" in paths
    assert "/api/v1/jobs/{job_id}/thumbnail" in paths

    assert "202" in paths["/api/v1/documents"]["post"]["responses"]


def test_request_body_size_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "STORAGE_MAX_UPLOAD_SIZE_BYTES",
        "1024",
    )

    application = create_app(
        app_lifespan=empty_lifespan,
    )

    with TestClient(
        application,
        raise_server_exceptions=False,
    ) as client:
        response = client.post(
            "/api/v1/documents",
            files={
                "file": (
                    "large.pdf",
                    b"%PDF-" + b"a" * (2 * 1024 * 1024),
                )
            },
        )

    assert response.status_code == 413
