import json
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from openpyxl import Workbook
from PIL import Image
from pypdf import PdfWriter

from backend.application.processing.models import (
    ExcelResult,
    ImageResult,
    PdfResult,
)
from backend.application.processing.processor import DocumentProcessor
from backend.core.config import ProcessingSettings, StorageSettings
from backend.domain.enums import DocumentType
from backend.domain.exceptions import (
    FileTooLargeError,
    InvalidDocumentError,
    InvalidFileContentError,
)
from backend.infrastructure.storage.local_storage import LocalFileStorage

pytestmark = pytest.mark.unit


@pytest.fixture
def storage_settings(tmp_path: Path) -> StorageSettings:
    return StorageSettings(
        root_path=tmp_path,
        max_upload_size_bytes=10 * 1024 * 1024,
    )


@pytest.fixture
def storage(
    storage_settings: StorageSettings,
) -> LocalFileStorage:
    return LocalFileStorage(storage_settings)


@pytest.fixture
def processor(
    storage_settings: StorageSettings,
    storage: LocalFileStorage,
) -> DocumentProcessor:
    return DocumentProcessor(
        ProcessingSettings(),
        storage_settings,
        storage,
    )


def test_dispatch_excel(
    storage: LocalFileStorage,
    processor: DocumentProcessor,
) -> None:
    workbook = Workbook()

    try:
        sheet = workbook["Sheet"]
        sheet.append(["Product", "Quantity"])
        sheet.append(["Laptop", 10])

        with BytesIO() as stream:
            workbook.save(stream)
            _ = stream.seek(0)
            document = storage.save("sample.xlsx", stream)
    finally:
        workbook.close()

    result = processor.process(
        document.storage_path,
        document.document_type,
    )

    assert isinstance(result, ExcelResult)
    assert result.worksheet_count == 1
    assert result.worksheets[0].rows == 2


def test_dispatch_pdf(
    storage: LocalFileStorage,
    processor: DocumentProcessor,
) -> None:
    writer = PdfWriter()

    try:
        _ = writer.add_blank_page(width=595, height=842)

        with BytesIO() as stream:
            _ = writer.write(stream)
            _ = stream.seek(0)
            document = storage.save("sample.pdf", stream)
    finally:
        writer.close()

    result = processor.process(
        document.storage_path,
        document.document_type,
    )

    assert isinstance(result, PdfResult)
    assert result.page_count == 1


def test_dispatch_image_and_json_serialization(
    storage: LocalFileStorage,
    processor: DocumentProcessor,
) -> None:
    with (
        Image.new("RGB", (400, 200), color="red") as image,
        BytesIO() as stream,
    ):
        image.save(stream, format="PNG")
        _ = stream.seek(0)
        document = storage.save("sample.png", stream)

    result = processor.process(
        document.storage_path,
        document.document_type,
    )

    assert isinstance(result, ImageResult)

    payload = result.model_dump(mode="json")
    serialized = json.dumps(payload)

    assert json.loads(serialized) == payload
    assert payload["document_type"] == "IMAGE"
    assert payload["width"] == 400
    assert payload["thumbnail_width"] == 256


def test_dispatch_rejects_modified_oversized_document(
    storage: LocalFileStorage,
    storage_settings: StorageSettings,
    processor: DocumentProcessor,
) -> None:
    document = storage.save(
        "sample.pdf",
        BytesIO(b"%PDF-1.7\nSample content"),
    )

    storage_settings.max_upload_size_bytes = 32

    path = storage.get_path(document.storage_path)
    _ = path.write_bytes(b"%PDF-1.7\n" + b"a" * 100)

    with pytest.raises(FileTooLargeError):
        _ = processor.process(
            document.storage_path,
            document.document_type,
        )


def test_dispatch_rejects_document_type_mismatch(
    storage: LocalFileStorage,
    processor: DocumentProcessor,
) -> None:
    document = storage.save(
        "sample.pdf",
        BytesIO(b"%PDF-1.7\nSample content"),
    )

    with pytest.raises(InvalidDocumentError):
        _ = processor.process(
            document.storage_path,
            DocumentType.IMAGE,
        )


def test_dispatch_revalidates_stored_content(
    storage: LocalFileStorage,
    processor: DocumentProcessor,
) -> None:
    document = storage.save(
        "sample.pdf",
        BytesIO(b"%PDF-1.7\nSample content"),
    )

    path = storage.get_path(document.storage_path)
    _ = path.write_bytes(b"Modified content")

    with pytest.raises(InvalidFileContentError):
        _ = processor.process(
            document.storage_path,
            document.document_type,
        )


def test_dispatch_missing_document(
    processor: DocumentProcessor,
) -> None:
    with pytest.raises(FileNotFoundError):
        _ = processor.process(
            f"{uuid4()}.pdf",
            DocumentType.PDF,
        )
