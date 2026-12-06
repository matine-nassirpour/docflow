from typing import Annotated

from fastapi import Depends, Request

from backend.api.lifespan import ApplicationResources
from backend.application.jobs.queries import JobQueryService
from backend.application.jobs.submission import JobSubmissionService
from backend.infrastructure.monitoring.readiness import ReadinessService
from backend.infrastructure.storage.local_storage import LocalFileStorage


def get_resources(
    request: Request,
) -> ApplicationResources:
    """Return resources initialized by the application lifespan."""
    resources = request.app.state.resources

    if resources is None:
        raise RuntimeError("Application resources are unavailable")

    if not isinstance(resources, ApplicationResources):
        raise TypeError("Invalid application resources type")

    return resources


type ResourcesDependency = Annotated[
    ApplicationResources,
    Depends(get_resources),
]


def get_submission_service(
    resources: ResourcesDependency,
) -> JobSubmissionService:
    """Provide the document submission service."""
    return resources.submission


def get_query_service(
    resources: ResourcesDependency,
) -> JobQueryService:
    """Provide the job query service."""
    return resources.queries


def get_storage(
    resources: ResourcesDependency,
) -> LocalFileStorage:
    """Provide local document storage."""
    return resources.storage


type SubmissionDependency = Annotated[
    JobSubmissionService,
    Depends(get_submission_service),
]

type QueryDependency = Annotated[
    JobQueryService,
    Depends(get_query_service),
]

type StorageDependency = Annotated[
    LocalFileStorage,
    Depends(get_storage),
]


def get_readiness_service(
    resources: ResourcesDependency,
) -> ReadinessService:
    """Provide the infrastructure readiness service."""
    return resources.readiness


type ReadinessDependency = Annotated[
    ReadinessService,
    Depends(get_readiness_service),
]
