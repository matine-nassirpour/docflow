from __future__ import annotations

import warnings
from io import BytesIO
from typing import TYPE_CHECKING, Literal

from PIL import Image, ImageOps

from backend.application.processing.models import ImageResult
from backend.domain.exceptions import (
    InvalidDocumentError,
    ProcessingLimitExceededError,
)

if TYPE_CHECKING:
    from pathlib import Path

    from backend.core.config import ProcessingSettings
    from backend.infrastructure.storage.local_storage import LocalFileStorage

type SupportedImageFormat = Literal["PNG", "JPEG"]

IMAGE_FORMATS = ("PNG", "JPEG")


class ImageProcessor:
    """Inspect images and generate bounded PNG thumbnails."""

    def __init__(
        self,
        settings: ProcessingSettings,
        storage: LocalFileStorage,
    ) -> None:
        self._settings = settings
        self._storage = storage

    def process(
        self,
        path: Path,
        document_storage_path: str,
    ) -> ImageResult:
        """Validate an image and store its generated thumbnail."""
        with (
            path.open("rb") as stream,
            warnings.catch_warnings(),
        ):
            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning,
            )

            try:
                with Image.open(stream, formats=IMAGE_FORMATS) as image:
                    self._validate_image(image)
                    image.verify()

                _ = stream.seek(0)

                with Image.open(stream, formats=IMAGE_FORMATS) as image:
                    result, content = self._prepare_thumbnail(image)

            except (
                Image.DecompressionBombError,
                Image.DecompressionBombWarning,
            ) as exc:
                raise ProcessingLimitExceededError(
                    "Image exceeds safe pixel limit"
                ) from exc

            except (OSError, SyntaxError, EOFError, ValueError) as exc:
                if isinstance(
                    exc,
                    (InvalidDocumentError, ProcessingLimitExceededError),
                ):
                    raise

                raise InvalidDocumentError("Invalid or unreadable image") from exc

        result.thumbnail_storage_path = self._storage.save_thumbnail(
            document_storage_path,
            content,
        )

        return result

    def _validate_image(self, image: Image.Image) -> None:
        if image.width * image.height > self._settings.max_image_pixels:
            raise ProcessingLimitExceededError("Image exceeds configured pixel limit")

        if getattr(image, "is_animated", False):
            raise InvalidDocumentError("Animated images are not supported")

    def _prepare_thumbnail(
        self,
        image: Image.Image,
    ) -> tuple[ImageResult, bytes]:
        image_format = self._get_format(image)
        width, height = image.size
        mode = image.mode

        _ = image.load()

        with (
            ImageOps.exif_transpose(image) as oriented,
            oriented.convert("RGBA") as converted,
        ):
            size = self._settings.thumbnail_size
            converted.thumbnail(
                (size, size),
                Image.Resampling.LANCZOS,
            )

            # Create a clean image without source metadata.
            with Image.new("RGBA", converted.size) as thumbnail:
                thumbnail.paste(converted)

                with BytesIO() as output:
                    thumbnail.save(output, format="PNG")
                    content = output.getvalue()

                result = ImageResult(
                    format=image_format,
                    width=width,
                    height=height,
                    mode=mode,
                    thumbnail_storage_path="",
                    thumbnail_width=thumbnail.width,
                    thumbnail_height=thumbnail.height,
                )

        return result, content

    @staticmethod
    def _get_format(image: Image.Image) -> SupportedImageFormat:
        if image.format == "PNG":
            return "PNG"

        if image.format == "JPEG":
            return "JPEG"

        raise InvalidDocumentError("Unsupported image format")
