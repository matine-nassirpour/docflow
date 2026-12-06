import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import cast
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from backend.api.schemas.errors import ErrorResponse
from backend.core.logging import normalize_identifier
from backend.domain.exceptions import (
    ArchiveLimitExceededError,
    DocumentValidationError,
    EmptyFileError,
    FileTooLargeError,
    InvalidFilenameError,
    InvalidJobStateError,
    JobNotFoundError,
    JobPublicationError,
    UnsupportedFileTypeError,
)

logger = logging.getLogger(__name__)

VALIDATION_ERRORS: dict[
    type[DocumentValidationError],
    tuple[int, str],
] = {
    InvalidFilenameError: (400, "INVALID_FILENAME"),
    EmptyFileError: (400, "EMPTY_FILE"),
    FileTooLargeError: (413, "FILE_TOO_LARGE"),
    ArchiveLimitExceededError: (413, "ARCHIVE_LIMIT_EXCEEDED"),
    UnsupportedFileTypeError: (415, "UNSUPPORTED_FILE_TYPE"),
}

HTTP_ERROR_CODES = {
    400: "BAD_REQUEST",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    413: "REQUEST_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "UNPROCESSABLE_CONTENT",
}


class ThumbnailNotFoundError(LookupError):
    """The requested thumbnail is unavailable."""


def error_response(
    status_code: int,
    code: str,
    message: str,
    job_id: UUID | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build a consistent API error response."""
    payload = ErrorResponse(
        code=code,
        message=message,
        job_id=job_id,
    )

    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers=headers,
    )


async def handle_document_validation(
    _request: Request,
    exc: DocumentValidationError,
) -> JSONResponse:
    status_code, code = VALIDATION_ERRORS.get(
        type(exc),
        (422, "INVALID_FILE_CONTENT"),
    )

    return error_response(
        status_code,
        code,
        str(exc),
    )


async def handle_job_not_found(
    _request: Request,
    _exc: JobNotFoundError,
) -> JSONResponse:
    return error_response(
        404,
        "JOB_NOT_FOUND",
        "Processing job not found",
    )


async def handle_thumbnail_not_found(
    _request: Request,
    _exc: ThumbnailNotFoundError,
) -> JSONResponse:
    return error_response(
        404,
        "THUMBNAIL_NOT_FOUND",
        "Thumbnail is unavailable",
    )


async def handle_invalid_job_state(
    _request: Request,
    exc: InvalidJobStateError,
) -> JSONResponse:
    return error_response(
        409,
        "INVALID_JOB_STATE",
        str(exc),
    )


async def handle_publication_error(
    _request: Request,
    exc: JobPublicationError,
) -> JSONResponse:
    return error_response(
        503,
        "JOB_PUBLICATION_UNCONFIRMED",
        "Job saved but publication could not be confirmed",
        job_id=UUID(exc.job_id),
    )


async def handle_database_error(
    _request: Request,
    exc: OperationalError,
) -> JSONResponse:
    logger.error(
        "Database operation failed",
        extra={"error_type": type(exc).__name__},
    )

    return error_response(
        503,
        "DATABASE_UNAVAILABLE",
        "Database temporarily unavailable",
    )


async def handle_request_validation(
    _request: Request,
    _exc: RequestValidationError,
) -> JSONResponse:
    return error_response(
        422,
        "REQUEST_VALIDATION_ERROR",
        "Invalid request parameters or body",
    )


async def handle_http_error(
    _request: Request,
    exc: HTTPException,
) -> JSONResponse:
    code = HTTP_ERROR_CODES.get(
        exc.status_code,
        "HTTP_ERROR",
    )

    detail = cast("object", exc.detail)
    message = detail if isinstance(detail, str) else "HTTP request failed"

    return error_response(
        exc.status_code,
        code,
        message,
        headers=exc.headers,
    )


async def handle_unexpected_error(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    request_id = normalize_identifier(getattr(request.state, "request_id", None))

    logger.error(
        "Unexpected API error",
        extra={
            "request_id": request_id,
            "error_type": type(exc).__name__,
        },
    )

    headers = {"X-Request-ID": request_id} if request_id is not None else None

    return error_response(
        500,
        "INTERNAL_ERROR",
        "An unexpected internal error occurred",
        headers=headers,
    )


def register_exception_handler[E: Exception](
    application: FastAPI,
    exception_type: type[E],
    handler: Callable[[Request, E], Awaitable[JSONResponse]],
) -> None:
    """Register a typed HTTP exception handler."""

    async def adapted_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        if not isinstance(exc, exception_type):
            raise TypeError("Unexpected exception type")

        return await handler(request, exc)

    application.add_exception_handler(
        exception_type,
        adapted_handler,
    )


def register_exception_handlers(
    application: FastAPI,
) -> None:
    """Register centralized API exception handlers."""
    register_exception_handler(
        application,
        DocumentValidationError,
        handle_document_validation,
    )
    register_exception_handler(
        application,
        JobNotFoundError,
        handle_job_not_found,
    )
    register_exception_handler(
        application,
        ThumbnailNotFoundError,
        handle_thumbnail_not_found,
    )
    register_exception_handler(
        application,
        InvalidJobStateError,
        handle_invalid_job_state,
    )
    register_exception_handler(
        application,
        JobPublicationError,
        handle_publication_error,
    )
    register_exception_handler(
        application,
        OperationalError,
        handle_database_error,
    )
    register_exception_handler(
        application,
        RequestValidationError,
        handle_request_validation,
    )
    register_exception_handler(
        application,
        HTTPException,
        handle_http_error,
    )
    application.add_exception_handler(
        Exception,
        handle_unexpected_error,
    )
