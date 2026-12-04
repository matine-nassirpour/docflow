from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Application health response."""

    status: Literal["ok"] = "ok"


@router.get(
    "/health",
    summary="Check application health",
)
def health_check() -> HealthResponse:
    """Return the application liveness status."""
    return HealthResponse()
