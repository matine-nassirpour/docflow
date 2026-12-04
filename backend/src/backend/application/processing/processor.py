from __future__ import annotations

from typing import TYPE_CHECKING

from backend.application.processing.excel import ExcelProcessor
from backend.application.processing.image import ImageProcessor
from backend.application.processing.pdf import PdfProcessor
from backend.domain.enums import DocumentType
from backend.domain.exceptions import FileTooLargeError, InvalidDocumentError
from backend.infrastructure.storage.validation import (
    validate_file_content,
    validate_filename,
)

if TYPE_CHECKING:
    from backend.application.processing.models import ProcessingResult
    from backend.core.config import ProcessingSettings, StorageSettings
    from backend.infrastructure.storage.local_storage import LocalFileStorage


class DocumentProcessor:
    """Dispatch stored documents to their concrete processors."""

    def __init__(
        self,
        settings: ProcessingSettings,
        storage_settings: StorageSettings,
        storage: LocalFileStorage,
    ) -> None:
        self._storage = storage
        self._storage_settings = storage_settings

        self._excel = ExcelProcessor(settings)
        self._pdf = PdfProcessor(settings)
        self._image = ImageProcessor(settings, storage)

    def process(
        self,
        storage_path: str,
        document_type: DocumentType,
    ) -> ProcessingResult:
        """Process a stored document according to its declared type."""
        path = self._storage.get_path(storage_path)

        if path.stat().st_size > self._storage_settings.max_upload_size_bytes:
            raise FileTooLargeError("Stored document exceeds maximum upload size")

        document_format = validate_filename(path.name)

        if document_format.document_type != document_type:
            raise InvalidDocumentError("Stored document type does not match its format")

        validate_file_content(
            path,
            document_format,
            self._storage_settings,
        )

        match document_type:
            case DocumentType.EXCEL:
                return self._excel.process(path)

            case DocumentType.PDF:
                return self._pdf.process(path)

            case DocumentType.IMAGE:
                return self._image.process(path, storage_path)
