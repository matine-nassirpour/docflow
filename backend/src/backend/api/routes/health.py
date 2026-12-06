from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel

from backend.api.dependencies import ReadinessDependency

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Application health response."""

    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    """Infrastructure readiness response."""

    status: Literal["ready", "not_ready"]
    dependencies: dict[str, bool]


@router.get(
    "/health",
    summary="Check application health",
)
@router.get(
    "/health/live",
    summary="Check application liveness",
)
def health_check() -> HealthResponse:
    """Return the application liveness status."""
    return HealthResponse()


@router.get(
    "/health/ready",
    summary="Check infrastructure readiness",
    responses={
        503: {
            "model": ReadinessResponse,
            "description": "One or more dependencies are unavailable",
        },
    },
)
def readiness_check(
    response: Response,
    readiness: ReadinessDependency,
) -> ReadinessResponse:
    """Verify the availability of infrastructure dependencies."""
    dependencies = readiness.check()
    ready = bool(dependencies) and all(dependencies.values())

    if not ready:
        response.status_code = 503

    return ReadinessResponse(
        status="ready" if ready else "not_ready",
        dependencies=dependencies,
    )
