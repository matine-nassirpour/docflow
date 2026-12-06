from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from backend.application.jobs.queries import JobQueryService
from backend.application.jobs.submission import JobSubmissionService
from backend.core.config import (
    CelerySettings,
    DatabaseSettings,
    ObservabilitySettings,
    StorageSettings,
)
from backend.core.logging import configure_logging
from backend.infrastructure.database.session import (
    create_database_engine,
    create_session_factory,
)
from backend.infrastructure.messaging.celery_app import create_celery_app
from backend.infrastructure.messaging.producer import publish_job
from backend.infrastructure.monitoring.readiness import (
    ReadinessService,
    create_readiness_service,
)
from backend.infrastructure.storage.local_storage import LocalFileStorage

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from fastapi import FastAPI


@dataclass(frozen=True, slots=True)
class ApplicationResources:
    """Resources shared by API request handlers."""

    submission: JobSubmissionService
    queries: JobQueryService
    storage: LocalFileStorage
    readiness: ReadinessService


@asynccontextmanager
async def lifespan(
    application: FastAPI,
) -> AsyncGenerator[None]:
    """Initialize and release application infrastructure."""
    configure_logging("api")

    database_settings = DatabaseSettings()
    celery_settings = CelerySettings()
    storage_settings = StorageSettings()

    engine = create_database_engine(database_settings)

    try:
        sessions = create_session_factory(engine)

        storage = LocalFileStorage(storage_settings)

        readiness = create_readiness_service(
            database_settings,
            celery_settings,
            storage_settings,
            ObservabilitySettings(),
        )

        with create_celery_app(celery_settings) as celery_app:
            resources = ApplicationResources(
                submission=JobSubmissionService(
                    sessions,
                    storage,
                    partial(publish_job, celery_app),
                ),
                queries=JobQueryService(sessions),
                storage=storage,
                readiness=readiness,
            )

            application.state.resources = resources

            try:
                yield
            finally:
                del application.state.resources

    finally:
        engine.dispose()
