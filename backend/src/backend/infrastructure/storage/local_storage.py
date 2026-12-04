from __future__ import annotations

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from uuid import uuid4

from backend.core.config import StorageSettings
from backend.domain.exceptions import (
    EmptyFileError,
    FileTooLargeError,
    InvalidStoragePathError,
)
from backend.infrastructure.storage.models import StoredDocument
from backend.infrastructure.storage.validation import (
    validate_file_content,
    validate_filename,
)

if TYPE_CHECKING:
    from typing import BinaryIO


STORAGE_KEY_PATTERN = re.compile(
    r"[0-9a-f]{8}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{12}"
    r"\.(xlsx|pdf|png|jpg|jpeg)"
)

THUMBNAIL_PREFIX = "thumbnail-"

THUMBNAIL_KEY_PATTERN = re.compile(
    r"thumbnail-"
    r"[0-9a-f]{8}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{12}"
    r"\.png"
)

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg"})


class LocalFileStorage:
    """Secure local storage for uploaded documents."""

    def __init__(self, settings: StorageSettings) -> None:
        self._settings = settings
        self._root = settings.root_path.resolve()
        self._root.mkdir(
            parents=True,
            exist_ok=True,
            mode=0o700,
        )

    def save(
        self,
        filename: str,
        stream: BinaryIO,
    ) -> StoredDocument:
        """Validate and store a binary document."""
        document_format = validate_filename(filename)

        storage_key = f"{uuid4()}{document_format.extension}"
        destination = self.get_path(storage_key)

        with TemporaryDirectory(dir=self._root) as directory:
            temporary_path = Path(directory) / "upload.tmp"

            size_bytes = self._write_stream(
                stream,
                temporary_path,
            )

            validate_file_content(
                temporary_path,
                document_format,
                self._settings,
            )

            temporary_path.chmod(0o600)
            _ = temporary_path.replace(destination)

        return StoredDocument(
            original_filename=filename,
            storage_path=storage_key,
            document_type=document_format.document_type,
            mime_type=document_format.mime_type,
            size_bytes=size_bytes,
        )

    def _write_stream(
        self,
        stream: BinaryIO,
        destination: Path,
    ) -> int:
        """Write a stream while enforcing the configured size limit."""
        size_bytes = 0

        with destination.open("wb") as target:
            while chunk := stream.read(self._settings.chunk_size_bytes):
                size_bytes += len(chunk)

                if size_bytes > self._settings.max_upload_size_bytes:
                    raise FileTooLargeError("Document exceeds maximum upload size")

                _ = target.write(chunk)

        if size_bytes == 0:
            raise EmptyFileError("Document is empty")

        return size_bytes

    def get_path(self, storage_path: str) -> Path:
        """Resolve a generated storage key to a local filesystem path."""
        if STORAGE_KEY_PATTERN.fullmatch(storage_path) is None:
            raise InvalidStoragePathError("Invalid document storage key")

        path = self._root / storage_path

        if path.is_symlink():
            raise InvalidStoragePathError(
                "Symbolic links are not allowed in document storage"
            )

        return path

    def delete(self, storage_path: str) -> None:
        """Delete a stored document if it exists."""
        path = self.get_path(storage_path)
        path.unlink(missing_ok=True)

    def get_thumbnail_path(self, storage_path: str) -> Path:
        """Resolve a generated thumbnail storage key."""
        if THUMBNAIL_KEY_PATTERN.fullmatch(storage_path) is None:
            raise InvalidStoragePathError("Invalid thumbnail storage key")

        path = self._root / storage_path

        if path.is_symlink():
            raise InvalidStoragePathError(
                "Symbolic links are not allowed in document storage"
            )

        return path

    def save_thumbnail(
        self,
        document_storage_path: str,
        content: bytes,
    ) -> str:
        """Atomically store a generated PNG thumbnail."""
        source = self.get_path(document_storage_path)

        if source.suffix not in IMAGE_EXTENSIONS:
            raise InvalidStoragePathError("Thumbnails require an image document")

        storage_key = f"{THUMBNAIL_PREFIX}{source.stem}.png"
        destination = self.get_thumbnail_path(storage_key)

        with TemporaryDirectory(dir=self._root) as directory:
            temporary_path = Path(directory) / "thumbnail.tmp"
            _ = temporary_path.write_bytes(content)
            temporary_path.chmod(0o600)
            _ = temporary_path.replace(destination)

        return storage_key

    def delete_thumbnail(self, storage_path: str) -> None:
        """Delete a generated thumbnail if it exists."""
        path = self.get_thumbnail_path(storage_path)
        path.unlink(missing_ok=True)
