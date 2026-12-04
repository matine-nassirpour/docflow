from enum import StrEnum


class DocumentType(StrEnum):
    """Supported document categories."""

    EXCEL = "EXCEL"
    PDF = "PDF"
    IMAGE = "IMAGE"


class JobStatus(StrEnum):
    """Business lifecycle states of a processing job."""

    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    RETRYING = "RETRYING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"
