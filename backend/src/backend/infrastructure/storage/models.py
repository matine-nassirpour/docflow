from dataclasses import dataclass

from backend.domain.enums import DocumentType


@dataclass(frozen=True, slots=True)
class DocumentFormat:
    """Supported document format metadata."""

    extension: str
    document_type: DocumentType
    mime_type: str


@dataclass(frozen=True, slots=True)
class StoredDocument:
    """Metadata describing a successfully stored document."""

    original_filename: str
    storage_path: str
    document_type: DocumentType
    mime_type: str
    size_bytes: int
