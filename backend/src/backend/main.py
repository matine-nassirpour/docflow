from fastapi import FastAPI

from backend.api.routes.health import router as health_router
from backend.core.config import Settings


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = Settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Asynchronous and distributed document processing API.",
    )

    application.include_router(health_router)

    return application


app = create_app()
