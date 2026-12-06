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
    StorageSettings,
)
from backend.infrastructure.database.session import (
    create_database_engine,
    create_session_factory,
)
from backend.infrastructure.messaging.celery_app import create_celery_app
from backend.infrastructure.messaging.producer import publish_job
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


@asynccontextmanager
async def lifespan(
    application: FastAPI,
) -> AsyncGenerator[None]:
    """Initialize and release application infrastructure."""
    engine = create_database_engine(DatabaseSettings())

    try:
        sessions = create_session_factory(engine)

        storage = LocalFileStorage(StorageSettings())

        with create_celery_app(CelerySettings()) as celery_app:
            resources = ApplicationResources(
                submission=JobSubmissionService(
                    sessions,
                    storage,
                    partial(publish_job, celery_app),
                ),
                queries=JobQueryService(sessions),
                storage=storage,
            )

            application.state.resources = resources

            try:
                yield
            finally:
                del application.state.resources

    finally:
        engine.dispose()
