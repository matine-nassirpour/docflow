import zlib
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from backend.core.config import StorageSettings
from backend.domain.enums import DocumentType
from backend.domain.exceptions import (
    ArchiveLimitExceededError,
    InvalidFileContentError,
    InvalidFilenameError,
    UnsupportedFileTypeError,
)
from backend.infrastructure.storage.models import DocumentFormat

MAX_FILENAME_LENGTH = 255
CONTROL_CHARACTER_LIMIT = 32
DELETE_CHARACTER = 127

SUPPORTED_FORMATS = {
    ".xlsx": DocumentFormat(
        extension=".xlsx",
        document_type=DocumentType.EXCEL,
        mime_type=("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ),
    ".pdf": DocumentFormat(
        extension=".pdf",
        document_type=DocumentType.PDF,
        mime_type="application/pdf",
    ),
    ".png": DocumentFormat(
        extension=".png",
        document_type=DocumentType.IMAGE,
        mime_type="image/png",
    ),
    ".jpg": DocumentFormat(
        extension=".jpg",
        document_type=DocumentType.IMAGE,
        mime_type="image/jpeg",
    ),
    ".jpeg": DocumentFormat(
        extension=".jpeg",
        document_type=DocumentType.IMAGE,
        mime_type="image/jpeg",
    ),
}

FILE_SIGNATURES = {
    ".xlsx": b"PK\x03\x04",
    ".pdf": b"%PDF-",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
}

REQUIRED_XLSX_ENTRIES = frozenset(
    {
        "[Content_Types].xml",
        "xl/workbook.xml",
    }
)

SUPPORTED_ZIP_COMPRESSION = frozenset(
    {
        ZIP_STORED,
        ZIP_DEFLATED,
    }
)


def validate_filename(filename: str) -> DocumentFormat:
    """Validate a filename and determine its expected document format."""
    if not filename or len(filename) > MAX_FILENAME_LENGTH:
        raise InvalidFilenameError("Invalid filename length")

    if filename != filename.strip():
        raise InvalidFilenameError("Invalid filename whitespace")

    if any(character in filename for character in ("/", "\\", ":")):
        raise InvalidFilenameError("Filename must not contain a path")

    if any(
        ord(character) < CONTROL_CHARACTER_LIMIT or ord(character) == DELETE_CHARACTER
        for character in filename
    ):
        raise InvalidFilenameError("Filename contains control characters")

    extension = Path(filename).suffix.lower()
    document_format = SUPPORTED_FORMATS.get(extension)

    if document_format is None:
        raise UnsupportedFileTypeError("Unsupported document extension")

    return document_format


def validate_file_content(
    path: Path,
    document_format: DocumentFormat,
    settings: StorageSettings,
) -> None:
    """Validate file signatures and supported archive structures."""
    expected_signature = FILE_SIGNATURES[document_format.extension]

    with path.open("rb") as stream:
        signature = stream.read(len(expected_signature))

    if signature != expected_signature:
        raise InvalidFileContentError("File content does not match its extension")

    if document_format.document_type == DocumentType.EXCEL:
        validate_xlsx_archive(path, settings)


def validate_xlsx_archive(
    path: Path,
    settings: StorageSettings,
) -> None:
    """Validate the structure and safety limits of an XLSX archive."""
    try:
        with ZipFile(path) as archive:
            validate_archive_structure(archive, settings)
            validate_archive_content(archive, settings)
    except (
        BadZipFile,
        RuntimeError,
        EOFError,
        UnicodeError,
        zlib.error,
    ) as exc:
        raise InvalidFileContentError("Invalid or corrupted XLSX archive") from exc


def validate_archive_structure(
    archive: ZipFile,
    settings: StorageSettings,
) -> None:
    """Check archive metadata before decompressing any member."""
    entries = archive.infolist()

    if len(entries) > settings.max_xlsx_entries:
        raise ArchiveLimitExceededError("XLSX archive contains too many entries")

    names = {entry.filename for entry in entries}

    if len(names) != len(entries):
        raise InvalidFileContentError("XLSX archive contains duplicate entries")

    if not REQUIRED_XLSX_ENTRIES.issubset(names):
        raise InvalidFileContentError("Required XLSX archive entries are missing")

    total_size = sum(entry.file_size for entry in entries)

    if total_size > settings.max_xlsx_uncompressed_size_bytes:
        raise ArchiveLimitExceededError("XLSX archive exceeds decompression size limit")

    for entry in entries:
        validate_archive_entry(entry)


def validate_archive_entry(entry: ZipInfo) -> None:
    """Reject unsafe or unsupported archive members."""
    entry_path = PurePosixPath(entry.filename)

    if (
        entry_path.is_absolute()
        or ".." in entry_path.parts
        or "\\" in entry.filename
        or ":" in entry.filename
    ):
        raise InvalidFileContentError("XLSX archive contains an unsafe entry path")

    if entry.flag_bits & 0x1:
        raise InvalidFileContentError(
            "Encrypted XLSX archive entries are not supported"
        )

    if entry.compress_type not in SUPPORTED_ZIP_COMPRESSION:
        raise InvalidFileContentError("Unsupported XLSX compression method")


def validate_archive_content(
    archive: ZipFile,
    settings: StorageSettings,
) -> None:
    """Read archive entries with a bounded decompression budget."""
    total_size = 0

    for entry in archive.infolist():
        with archive.open(entry) as stream:
            while chunk := stream.read(settings.chunk_size_bytes):
                total_size += len(chunk)

                if total_size > settings.max_xlsx_uncompressed_size_bytes:
                    raise ArchiveLimitExceededError(
                        "XLSX archive exceeds decompression size limit"
                    )
