from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from fastapi import FastAPI

from backend.api.errors import register_exception_handlers
from backend.api.lifespan import lifespan
from backend.api.middleware import RequestMonitoringMiddleware
from backend.api.routes.documents import router as documents_router
from backend.api.routes.health import router as health_router
from backend.api.routes.jobs import router as jobs_router
from backend.core.config import Settings, StorageSettings

MULTIPART_OVERHEAD_BYTES = 1024 * 1024

type ApplicationLifespan = Callable[
    [FastAPI],
    AbstractAsyncContextManager[None],
]


def create_app(
    *,
    app_lifespan: ApplicationLifespan = lifespan,
) -> FastAPI:
    """Create and configure the DocFlow REST API."""
    settings = Settings()
    storage_settings = StorageSettings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Asynchronous and distributed document processing API. "
            "Submit XLSX, PDF, PNG and JPEG documents, monitor "
            "persistent processing jobs, and retrieve results."
        ),
        lifespan=app_lifespan,
        max_body_size=(
            storage_settings.max_upload_size_bytes + MULTIPART_OVERHEAD_BYTES
        ),
    )

    register_exception_handlers(application)

    application.add_middleware(RequestMonitoringMiddleware)

    application.include_router(health_router)

    application.include_router(
        documents_router,
        prefix="/api/v1",
    )

    application.include_router(
        jobs_router,
        prefix="/api/v1",
    )

    return application


app = create_app()
