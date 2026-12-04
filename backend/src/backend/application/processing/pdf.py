from __future__ import annotations

from typing import TYPE_CHECKING

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from backend.application.processing.models import PdfMetadata, PdfResult
from backend.domain.exceptions import (
    EncryptedPdfError,
    InvalidDocumentError,
    ProcessingLimitExceededError,
)

if TYPE_CHECKING:
    from pathlib import Path

    from backend.core.config import ProcessingSettings


class PdfProcessor:
    """Extract bounded metadata and text from PDF documents."""

    def __init__(self, settings: ProcessingSettings) -> None:
        self._settings = settings

    def process(self, path: Path) -> PdfResult:
        """Inspect a PDF document."""
        with path.open("rb") as stream:
            try:
                reader = PdfReader(stream, strict=True)
                return self._inspect(reader)
            except (
                PdfReadError,
                EOFError,
                KeyError,
                IndexError,
                TypeError,
                RecursionError,
            ) as exc:
                raise InvalidDocumentError(
                    "Invalid or unreadable PDF document"
                ) from exc

    def _inspect(self, reader: PdfReader) -> PdfResult:
        if reader.is_encrypted:
            raise EncryptedPdfError("Encrypted PDF documents are not supported")

        page_count = len(reader.pages)

        if page_count == 0:
            raise InvalidDocumentError("PDF document does not contain any pages")

        if page_count > self._settings.max_pdf_pages:
            raise ProcessingLimitExceededError("PDF document exceeds page count limit")

        preview, truncated = self._extract_preview(reader)

        return PdfResult(
            page_count=page_count,
            metadata=self._extract_metadata(reader),
            text_preview=preview,
            text_preview_truncated=truncated,
        )

    def _extract_metadata(
        self,
        reader: PdfReader,
    ) -> PdfMetadata:
        metadata = reader.metadata

        if metadata is None:
            return PdfMetadata()

        return PdfMetadata(
            title=self._limit_metadata(metadata.title),
            author=self._limit_metadata(metadata.author),
            subject=self._limit_metadata(metadata.subject),
            creator=self._limit_metadata(metadata.creator),
            producer=self._limit_metadata(metadata.producer),
        )

    def _limit_metadata(self, value: str | None) -> str | None:
        if value is None:
            return None

        return value[: self._settings.max_pdf_metadata_chars]

    def _extract_preview(
        self,
        reader: PdfReader,
    ) -> tuple[str, bool]:
        limit = self._settings.max_pdf_preview_chars
        parts: list[str] = []
        size = 0

        for page in reader.pages:
            text = page.extract_text().strip()

            if not text:
                continue

            part = f"\n{text}" if parts else text
            remaining = limit - size

            if len(part) > remaining:
                parts.append(part[:remaining])
                return "".join(parts), True

            parts.append(part)
            size += len(part)

        return "".join(parts), False
