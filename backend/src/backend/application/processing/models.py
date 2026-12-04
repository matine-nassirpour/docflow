from typing import Literal

from pydantic import BaseModel

from backend.domain.enums import DocumentType


class WorksheetResult(BaseModel):
    """Summary of a single Excel worksheet."""

    name: str
    rows: int
    columns: int


class ExcelResult(BaseModel):
    """Result of an Excel document inspection."""

    document_type: Literal[DocumentType.EXCEL] = DocumentType.EXCEL
    worksheet_count: int
    worksheets: list[WorksheetResult]


class PdfMetadata(BaseModel):
    """Selected and bounded PDF metadata."""

    title: str | None = None
    author: str | None = None
    subject: str | None = None
    creator: str | None = None
    producer: str | None = None


class PdfResult(BaseModel):
    """Result of a PDF document inspection."""

    document_type: Literal[DocumentType.PDF] = DocumentType.PDF
    page_count: int
    metadata: PdfMetadata
    text_preview: str
    text_preview_truncated: bool


class ImageResult(BaseModel):
    """Result of an image document inspection."""

    document_type: Literal[DocumentType.IMAGE] = DocumentType.IMAGE
    format: Literal["PNG", "JPEG"]
    width: int
    height: int
    mode: str
    thumbnail_storage_path: str
    thumbnail_width: int
    thumbnail_height: int


type ProcessingResult = ExcelResult | PdfResult | ImageResult
