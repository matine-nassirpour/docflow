from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import (
    ContentStream,
    DictionaryObject,
    NameObject,
)

from backend.application.processing.pdf import PdfProcessor
from backend.core.config import ProcessingSettings
from backend.domain.exceptions import (
    EncryptedPdfError,
    InvalidDocumentError,
    ProcessingLimitExceededError,
)

pytestmark = pytest.mark.unit


def create_blank_pdf(
    path: Path,
    page_count: int,
    *,
    encrypted: bool = False,
) -> None:
    writer = PdfWriter()

    try:
        for _ in range(page_count):
            _ = writer.add_blank_page(width=595, height=842)

        writer.add_metadata(
            {
                "/Title": "DocFlow sample",
                "/Author": "DocFlow",
                "/Subject": "Processing test",
            }
        )

        if encrypted:
            writer.encrypt("sample-test-password")

        with path.open("wb") as stream:
            _ = writer.write(stream)
    finally:
        writer.close()


def create_text_pdf(path: Path) -> None:
    writer = PdfWriter()

    try:
        page = writer.add_blank_page(width=595, height=842)

        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )

        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )

        content = ContentStream(None, writer)
        content.set_data(b"BT /F1 12 Tf 50 750 Td (Hello DocFlow) Tj ET")

        page.replace_contents(content)

        with path.open("wb") as stream:
            _ = writer.write(stream)
    finally:
        writer.close()


@pytest.fixture
def pdf_path(tmp_path: Path) -> Path:
    path = tmp_path / "sample.pdf"
    create_blank_pdf(path, page_count=3)

    return path


def test_pdf_extracts_page_count_and_metadata(
    pdf_path: Path,
) -> None:
    result = PdfProcessor(ProcessingSettings()).process(pdf_path)

    assert result.document_type == "PDF"
    assert result.page_count == 3
    assert result.metadata.title == "DocFlow sample"
    assert result.metadata.author == "DocFlow"
    assert result.metadata.subject == "Processing test"


def test_pdf_without_text_is_accepted(
    pdf_path: Path,
) -> None:
    result = PdfProcessor(ProcessingSettings()).process(pdf_path)

    assert result.text_preview == ""
    assert not result.text_preview_truncated


def test_pdf_extracts_real_text(tmp_path: Path) -> None:
    path = tmp_path / "text.pdf"
    create_text_pdf(path)

    result = PdfProcessor(ProcessingSettings()).process(path)

    assert result.text_preview == "Hello DocFlow"
    assert not result.text_preview_truncated


def test_pdf_text_preview_is_bounded(
    tmp_path: Path,
) -> None:
    path = tmp_path / "text.pdf"
    create_text_pdf(path)

    settings = ProcessingSettings(max_pdf_preview_chars=5)

    result = PdfProcessor(settings).process(path)

    assert result.text_preview == "Hello"
    assert result.text_preview_truncated


def test_pdf_exact_preview_limit_is_not_truncated(
    tmp_path: Path,
) -> None:
    path = tmp_path / "text.pdf"
    create_text_pdf(path)

    settings = ProcessingSettings(
        max_pdf_preview_chars=len("Hello DocFlow"),
    )

    result = PdfProcessor(settings).process(path)

    assert result.text_preview == "Hello DocFlow"
    assert not result.text_preview_truncated


def test_pdf_metadata_is_bounded(pdf_path: Path) -> None:
    settings = ProcessingSettings(max_pdf_metadata_chars=7)

    result = PdfProcessor(settings).process(pdf_path)

    assert result.metadata.title == "DocFlow"
    assert result.metadata.subject == "Process"


def test_pdf_page_limit(pdf_path: Path) -> None:
    processor = PdfProcessor(
        ProcessingSettings(max_pdf_pages=2),
    )

    with pytest.raises(ProcessingLimitExceededError):
        _ = processor.process(pdf_path)


def test_pdf_exact_page_limit(pdf_path: Path) -> None:
    result = PdfProcessor(
        ProcessingSettings(max_pdf_pages=3),
    ).process(pdf_path)

    assert result.page_count == 3


def test_encrypted_pdf_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "encrypted.pdf"

    create_blank_pdf(
        path,
        page_count=1,
        encrypted=True,
    )

    with pytest.raises(EncryptedPdfError):
        _ = PdfProcessor(ProcessingSettings()).process(path)


def test_pdf_without_pages_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "empty.pdf"
    create_blank_pdf(path, page_count=0)

    with pytest.raises(InvalidDocumentError):
        _ = PdfProcessor(ProcessingSettings()).process(path)


def test_corrupted_pdf_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "invalid.pdf"
    _ = path.write_bytes(b"%PDF-1.7\nInvalid PDF content")

    with pytest.raises(InvalidDocumentError):
        _ = PdfProcessor(ProcessingSettings()).process(path)


def test_missing_pdf_remains_technical_failure(
    tmp_path: Path,
) -> None:
    with pytest.raises(FileNotFoundError):
        _ = PdfProcessor(ProcessingSettings()).process(
            tmp_path / "missing.pdf",
        )
