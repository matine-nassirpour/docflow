from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from backend.core.config import StorageSettings
from backend.domain.enums import DocumentType
from backend.domain.exceptions import (
    EmptyFileError,
    FileTooLargeError,
    InvalidFileContentError,
    InvalidFilenameError,
    InvalidStoragePathError,
    UnsupportedFileTypeError,
)
from backend.infrastructure.storage.local_storage import LocalFileStorage

pytestmark = pytest.mark.unit

PDF_CONTENT = b"%PDF-1.7\nSample document content"


@pytest.fixture
def settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> StorageSettings:
    monkeypatch.setenv("STORAGE_ROOT_PATH", str(tmp_path))
    monkeypatch.setenv("STORAGE_MAX_UPLOAD_SIZE_BYTES", "1024")
    monkeypatch.setenv("STORAGE_CHUNK_SIZE_BYTES", "8")

    return StorageSettings()


@pytest.fixture
def storage(settings: StorageSettings) -> LocalFileStorage:
    return LocalFileStorage(settings)


class InterruptedStream(BytesIO):
    """Binary stream simulating an interrupted upload."""

    def read(self, size: int | None = -1, /) -> bytes:
        if self.tell():
            raise OSError("Simulated stream failure")

        return super().read(size)


def test_storage_creates_missing_directory(
    settings: StorageSettings,
    tmp_path: Path,
) -> None:
    settings.root_path = tmp_path / "nested" / "storage"

    _ = LocalFileStorage(settings)

    assert settings.root_path.is_dir()


def test_save_document_returns_metadata(
    storage: LocalFileStorage,
) -> None:
    document = storage.save(
        "report.pdf",
        BytesIO(PDF_CONTENT),
    )

    assert document.original_filename == "report.pdf"
    assert document.document_type == DocumentType.PDF
    assert document.mime_type == "application/pdf"
    assert document.size_bytes == len(PDF_CONTENT)


def test_saved_file_contains_original_bytes(
    storage: LocalFileStorage,
) -> None:
    document = storage.save(
        "report.pdf",
        BytesIO(PDF_CONTENT),
    )

    path = storage.get_path(document.storage_path)

    assert path.is_file()
    assert path.read_bytes() == PDF_CONTENT


def test_storage_key_uses_generated_uuid(
    storage: LocalFileStorage,
) -> None:
    document = storage.save(
        "My annual report.PDF",
        BytesIO(PDF_CONTENT),
    )

    key = Path(document.storage_path)

    assert key.suffix == ".pdf"
    assert UUID(key.stem).version == 4
    assert not key.is_absolute()
    assert key.name == document.storage_path
    assert document.original_filename == "My annual report.PDF"


def test_identical_filenames_produce_distinct_storage_keys(
    storage: LocalFileStorage,
) -> None:
    first = storage.save(
        "report.pdf",
        BytesIO(PDF_CONTENT),
    )

    second = storage.save(
        "report.pdf",
        BytesIO(PDF_CONTENT),
    )

    assert first.storage_path != second.storage_path
    assert storage.get_path(first.storage_path).is_file()
    assert storage.get_path(second.storage_path).is_file()


def test_file_at_exact_size_limit_is_accepted(
    settings: StorageSettings,
) -> None:
    settings.max_upload_size_bytes = len(PDF_CONTENT)
    storage = LocalFileStorage(settings)

    document = storage.save(
        "report.pdf",
        BytesIO(PDF_CONTENT),
    )

    assert document.size_bytes == settings.max_upload_size_bytes


def test_oversized_file_is_rejected_and_cleaned_up(
    settings: StorageSettings,
) -> None:
    settings.max_upload_size_bytes = 16
    storage = LocalFileStorage(settings)

    with pytest.raises(FileTooLargeError):
        _ = storage.save(
            "report.pdf",
            BytesIO(PDF_CONTENT),
        )

    assert list(settings.root_path.iterdir()) == []


def test_empty_file_is_rejected_and_cleaned_up(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    with pytest.raises(EmptyFileError):
        _ = storage.save("empty.pdf", BytesIO())

    assert list(tmp_path.iterdir()) == []


def test_invalid_content_is_rejected_and_cleaned_up(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    with pytest.raises(InvalidFileContentError):
        _ = storage.save(
            "fake.pdf",
            BytesIO(b"Invalid PDF content"),
        )

    assert list(tmp_path.iterdir()) == []


def test_invalid_filename_is_rejected_before_storage(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    with pytest.raises(InvalidFilenameError):
        _ = storage.save(
            "../report.pdf",
            BytesIO(PDF_CONTENT),
        )

    assert list(tmp_path.iterdir()) == []


def test_unsupported_file_is_rejected_before_storage(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    with pytest.raises(UnsupportedFileTypeError):
        _ = storage.save(
            "report.exe",
            BytesIO(PDF_CONTENT),
        )

    assert list(tmp_path.iterdir()) == []


def test_interrupted_stream_is_cleaned_up(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    with pytest.raises(OSError, match="Simulated stream failure"):
        _ = storage.save(
            "report.pdf",
            InterruptedStream(PDF_CONTENT),
        )

    assert list(tmp_path.iterdir()) == []


def test_successful_save_leaves_no_temporary_files(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    document = storage.save(
        "report.pdf",
        BytesIO(PDF_CONTENT),
    )

    assert list(tmp_path.iterdir()) == [storage.get_path(document.storage_path)]


def test_delete_removes_document(
    storage: LocalFileStorage,
) -> None:
    document = storage.save(
        "report.pdf",
        BytesIO(PDF_CONTENT),
    )

    path = storage.get_path(document.storage_path)

    storage.delete(document.storage_path)

    assert not path.exists()


def test_delete_missing_file_is_idempotent(
    storage: LocalFileStorage,
) -> None:
    storage_path = f"{uuid4()}.pdf"

    storage.delete(storage_path)
    storage.delete(storage_path)

    assert not storage.get_path(storage_path).exists()


@pytest.mark.parametrize(
    "storage_path",
    [
        "../report.pdf",
        "/tmp/report.pdf",
        r"..\report.pdf",
        "report.pdf",
        "invalid.exe",
        "",
    ],
)
def test_unsafe_storage_keys_are_rejected(
    storage: LocalFileStorage,
    storage_path: str,
) -> None:
    with pytest.raises(InvalidStoragePathError):
        _ = storage.get_path(storage_path)


def test_symbolic_link_is_rejected(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    external_file = tmp_path / "external.txt"
    _ = external_file.write_bytes(b"Protected content")

    storage_path = f"{uuid4()}.pdf"
    link = tmp_path / storage_path

    link.symlink_to(external_file)

    with pytest.raises(InvalidStoragePathError):
        _ = storage.get_path(storage_path)

    with pytest.raises(InvalidStoragePathError):
        storage.delete(storage_path)

    assert external_file.read_bytes() == b"Protected content"


def test_storage_does_not_close_caller_stream(
    storage: LocalFileStorage,
) -> None:
    with BytesIO(PDF_CONTENT) as stream:
        _ = storage.save("report.pdf", stream)

        assert not stream.closed
