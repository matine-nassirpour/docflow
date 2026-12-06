from uuid import UUID

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Consistent public API error representation."""

    code: str
    message: str
    job_id: UUID | None = None
