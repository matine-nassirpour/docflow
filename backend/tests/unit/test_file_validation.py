from pathlib import Path
from zipfile import ZIP_BZIP2, ZIP_STORED, ZipFile, ZipInfo

import pytest

from backend.core.config import StorageSettings
from backend.domain.enums import DocumentType
from backend.domain.exceptions import (
    ArchiveLimitExceededError,
    InvalidFileContentError,
    InvalidFilenameError,
    UnsupportedFileTypeError,
)
from backend.infrastructure.storage.validation import (
    validate_archive_content,
    validate_archive_entry,
    validate_file_content,
    validate_filename,
)

pytestmark = pytest.mark.unit

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

PDF_CONTENT = b"%PDF-1.7\nSample content"
PNG_CONTENT = b"\x89PNG\r\n\x1a\nSample content"
JPEG_CONTENT = b"\xff\xd8\xffSample content"


@pytest.fixture
def settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> StorageSettings:
    monkeypatch.setenv("STORAGE_ROOT_PATH", str(tmp_path))
    monkeypatch.setenv("STORAGE_MAX_UPLOAD_SIZE_BYTES", "10485760")
    monkeypatch.setenv(
        "STORAGE_MAX_XLSX_UNCOMPRESSED_SIZE_BYTES",
        "52428800",
    )
    monkeypatch.setenv("STORAGE_MAX_XLSX_ENTRIES", "2000")
    monkeypatch.setenv("STORAGE_CHUNK_SIZE_BYTES", "64")

    return StorageSettings()


def create_xlsx_archive(
    path: Path,
    *,
    extra_entries: dict[str, bytes] | None = None,
) -> None:
    """Create a synthetic ZIP container with XLSX entry names."""
    with ZipFile(path, "w", compression=ZIP_STORED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            b"<Types/>",
        )
        archive.writestr(
            "xl/workbook.xml",
            b"<workbook/>",
        )

        if extra_entries is not None:
            for name, content in extra_entries.items():
                archive.writestr(name, content)


@pytest.mark.parametrize(
    ("filename", "document_type", "mime_type"),
    [
        ("report.xlsx", DocumentType.EXCEL, XLSX_CONTENT_TYPE),
        ("report.pdf", DocumentType.PDF, "application/pdf"),
        ("image.png", DocumentType.IMAGE, "image/png"),
        ("image.jpg", DocumentType.IMAGE, "image/jpeg"),
        ("image.jpeg", DocumentType.IMAGE, "image/jpeg"),
        ("REPORT.PDF", DocumentType.PDF, "application/pdf"),
    ],
)
def test_supported_document_formats(
    filename: str,
    document_type: DocumentType,
    mime_type: str,
) -> None:
    document_format = validate_filename(filename)

    assert document_format.document_type == document_type
    assert document_format.mime_type == mime_type
    assert document_format.extension == Path(filename).suffix.lower()


@pytest.mark.parametrize(
    "filename",
    [
        "",
        "a" * 256 + ".pdf",
        " report.pdf",
        "report.pdf ",
        "../report.pdf",
        "/tmp/report.pdf",
        r"..\report.pdf",
        r"C:\report.pdf",
        "report\x00.pdf",
        "report\n.pdf",
        "report\x7f.pdf",
    ],
)
def test_invalid_filenames_are_rejected(
    filename: str,
) -> None:
    with pytest.raises(InvalidFilenameError):
        _ = validate_filename(filename)


@pytest.mark.parametrize(
    "filename",
    [
        "report.exe",
        "report.xls",
        "report.docx",
        "report.zip",
        "report.pdf.exe",
        "report",
    ],
)
def test_unsupported_extensions_are_rejected(
    filename: str,
) -> None:
    with pytest.raises(UnsupportedFileTypeError):
        _ = validate_filename(filename)


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("sample.pdf", PDF_CONTENT),
        ("sample.png", PNG_CONTENT),
        ("sample.jpg", JPEG_CONTENT),
        ("sample.jpeg", JPEG_CONTENT),
    ],
)
def test_matching_file_signatures_are_accepted(
    tmp_path: Path,
    settings: StorageSettings,
    filename: str,
    content: bytes,
) -> None:
    path = tmp_path / filename
    _ = path.write_bytes(content)

    document_format = validate_filename(filename)

    validate_file_content(path, document_format, settings)


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("sample.pdf", PNG_CONTENT),
        ("sample.png", PDF_CONTENT),
        ("sample.jpg", b"Invalid image"),
        ("sample.xlsx", PDF_CONTENT),
    ],
)
def test_mismatched_signatures_are_rejected(
    tmp_path: Path,
    settings: StorageSettings,
    filename: str,
    content: bytes,
) -> None:
    path = tmp_path / filename
    _ = path.write_bytes(content)

    document_format = validate_filename(filename)

    with pytest.raises(InvalidFileContentError):
        validate_file_content(path, document_format, settings)


def test_xlsx_container_is_accepted(
    tmp_path: Path,
    settings: StorageSettings,
) -> None:
    path = tmp_path / "sample.xlsx"
    create_xlsx_archive(path)

    validate_file_content(
        path,
        validate_filename(path.name),
        settings,
    )


def test_corrupted_xlsx_is_rejected(
    tmp_path: Path,
    settings: StorageSettings,
) -> None:
    path = tmp_path / "corrupted.xlsx"
    _ = path.write_bytes(b"PK\x03\x04Invalid archive")

    with pytest.raises(InvalidFileContentError):
        validate_file_content(
            path,
            validate_filename(path.name),
            settings,
        )


def test_non_xlsx_zip_is_rejected(
    tmp_path: Path,
    settings: StorageSettings,
) -> None:
    path = tmp_path / "fake.xlsx"

    with ZipFile(path, "w") as archive:
        archive.writestr("unrelated.txt", b"Sample content")

    with pytest.raises(InvalidFileContentError):
        validate_file_content(
            path,
            validate_filename(path.name),
            settings,
        )


def test_xlsx_entry_count_limit(
    tmp_path: Path,
    settings: StorageSettings,
) -> None:
    path = tmp_path / "sample.xlsx"
    create_xlsx_archive(path)

    settings.max_xlsx_entries = 1

    with pytest.raises(ArchiveLimitExceededError):
        validate_file_content(
            path,
            validate_filename(path.name),
            settings,
        )


def test_xlsx_declared_decompression_size_limit(
    tmp_path: Path,
    settings: StorageSettings,
) -> None:
    path = tmp_path / "sample.xlsx"

    create_xlsx_archive(
        path,
        extra_entries={"large.txt": b"a" * 1024},
    )

    settings.max_xlsx_uncompressed_size_bytes = 128

    with pytest.raises(ArchiveLimitExceededError):
        validate_file_content(
            path,
            validate_filename(path.name),
            settings,
        )


def test_xlsx_actual_decompression_budget(
    tmp_path: Path,
    settings: StorageSettings,
) -> None:
    path = tmp_path / "sample.xlsx"

    create_xlsx_archive(
        path,
        extra_entries={"large.txt": b"a" * 1024},
    )

    settings.max_xlsx_uncompressed_size_bytes = 128

    with (
        ZipFile(path) as archive,
        pytest.raises(ArchiveLimitExceededError),
    ):
        validate_archive_content(archive, settings)


@pytest.mark.parametrize(
    "entry_name",
    [
        "../outside.xml",
        "/outside.xml",
        r"..\outside.xml",
        "C:/outside.xml",
    ],
)
def test_unsafe_archive_paths_are_rejected(
    tmp_path: Path,
    settings: StorageSettings,
    entry_name: str,
) -> None:
    path = tmp_path / "sample.xlsx"

    create_xlsx_archive(
        path,
        extra_entries={entry_name: b"Invalid entry"},
    )

    with pytest.raises(InvalidFileContentError):
        validate_file_content(
            path,
            validate_filename(path.name),
            settings,
        )


def test_encrypted_archive_entry_is_rejected() -> None:
    entry = ZipInfo("xl/workbook.xml")
    entry.flag_bits = 0x1

    with pytest.raises(InvalidFileContentError):
        validate_archive_entry(entry)


def test_unsupported_archive_compression_is_rejected() -> None:
    entry = ZipInfo("xl/workbook.xml")
    entry.compress_type = ZIP_BZIP2

    with pytest.raises(InvalidFileContentError):
        validate_archive_entry(entry)


def test_duplicate_archive_entries_are_rejected(
    tmp_path: Path,
    settings: StorageSettings,
) -> None:
    path = tmp_path / "sample.xlsx"

    with ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", b"<Types/>")
        archive.writestr("xl/workbook.xml", b"<workbook/>")

        with pytest.warns(UserWarning, match="Duplicate name"):
            archive.writestr("xl/workbook.xml", b"<workbook/>")

    with pytest.raises(InvalidFileContentError):
        validate_file_content(
            path,
            validate_filename(path.name),
            settings,
        )


def test_corrupted_archive_entry_crc_is_rejected(
    tmp_path: Path,
    settings: StorageSettings,
) -> None:
    path = tmp_path / "sample.xlsx"
    create_xlsx_archive(path)

    corrupted_content = path.read_bytes().replace(
        b"<workbook/>",
        b"<workbooK/>",
    )

    _ = path.write_bytes(corrupted_content)

    with pytest.raises(InvalidFileContentError):
        validate_file_content(
            path,
            validate_filename(path.name),
            settings,
        )
