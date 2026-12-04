from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from backend.application.processing.image import ImageProcessor
from backend.core.config import ProcessingSettings, StorageSettings
from backend.domain.exceptions import (
    InvalidDocumentError,
    InvalidStoragePathError,
    ProcessingLimitExceededError,
)
from backend.infrastructure.storage.local_storage import LocalFileStorage

pytestmark = pytest.mark.unit


@pytest.fixture
def storage(tmp_path: Path) -> LocalFileStorage:
    return LocalFileStorage(
        StorageSettings(root_path=tmp_path),
    )


def create_image_content(
    image_format: str,
    size: tuple[int, int],
) -> bytes:
    with (
        Image.new("RGB", size, color="blue") as image,
        BytesIO() as stream,
    ):
        image.save(stream, format=image_format)
        return stream.getvalue()


@pytest.mark.parametrize(
    ("filename", "image_format"),
    [
        ("sample.png", "PNG"),
        ("sample.jpg", "JPEG"),
        ("sample.jpeg", "JPEG"),
    ],
)
def test_image_processing(
    storage: LocalFileStorage,
    filename: str,
    image_format: str,
) -> None:
    content = create_image_content(image_format, (800, 400))

    document = storage.save(filename, BytesIO(content))

    processor = ImageProcessor(
        ProcessingSettings(),
        storage,
    )

    result = processor.process(
        storage.get_path(document.storage_path),
        document.storage_path,
    )

    assert result.document_type == "IMAGE"
    assert result.format == image_format
    assert result.width == 800
    assert result.height == 400
    assert result.mode == "RGB"
    assert result.thumbnail_width == 256
    assert result.thumbnail_height == 128

    thumbnail_path = storage.get_thumbnail_path(
        result.thumbnail_storage_path,
    )

    with Image.open(thumbnail_path) as thumbnail:
        assert thumbnail.format == "PNG"
        assert thumbnail.size == (256, 128)
        _ = thumbnail.load()


def test_small_image_is_not_enlarged(
    storage: LocalFileStorage,
) -> None:
    content = create_image_content("PNG", (80, 40))

    document = storage.save(
        "small.png",
        BytesIO(content),
    )

    processor = ImageProcessor(
        ProcessingSettings(),
        storage,
    )

    result = processor.process(
        storage.get_path(document.storage_path),
        document.storage_path,
    )

    assert result.thumbnail_width == 80
    assert result.thumbnail_height == 40


def test_image_pixel_limit(
    storage: LocalFileStorage,
) -> None:
    content = create_image_content("PNG", (100, 100))

    document = storage.save(
        "large.png",
        BytesIO(content),
    )

    processor = ImageProcessor(
        ProcessingSettings(max_image_pixels=9999),
        storage,
    )

    with pytest.raises(ProcessingLimitExceededError):
        _ = processor.process(
            storage.get_path(document.storage_path),
            document.storage_path,
        )


def test_image_at_exact_pixel_limit_is_accepted(
    storage: LocalFileStorage,
) -> None:
    content = create_image_content("PNG", (100, 100))
    document = storage.save("sample.png", BytesIO(content))

    processor = ImageProcessor(
        ProcessingSettings(max_image_pixels=10_000),
        storage,
    )

    result = processor.process(
        storage.get_path(document.storage_path),
        document.storage_path,
    )

    assert result.width * result.height == 10_000


@pytest.mark.parametrize("pixel_limit", [6000, 1000])
def test_pillow_decompression_protection(
    storage: LocalFileStorage,
    monkeypatch: pytest.MonkeyPatch,
    pixel_limit: int,
) -> None:
    content = create_image_content("PNG", (100, 100))
    document = storage.save("sample.png", BytesIO(content))

    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", pixel_limit)

    processor = ImageProcessor(ProcessingSettings(), storage)

    with pytest.raises(ProcessingLimitExceededError):
        _ = processor.process(
            storage.get_path(document.storage_path),
            document.storage_path,
        )


def test_corrupted_image_is_rejected(
    storage: LocalFileStorage,
) -> None:
    document = storage.save(
        "corrupted.png",
        BytesIO(b"\x89PNG\r\n\x1a\nInvalid image"),
    )

    processor = ImageProcessor(ProcessingSettings(), storage)

    with pytest.raises(InvalidDocumentError):
        _ = processor.process(
            storage.get_path(document.storage_path),
            document.storage_path,
        )


def test_animated_png_is_rejected(
    storage: LocalFileStorage,
) -> None:
    with (
        Image.new("RGB", (20, 20), color="red") as first,
        Image.new("RGB", (20, 20), color="blue") as second,
        BytesIO() as stream,
    ):
        first.save(
            stream,
            format="PNG",
            save_all=True,
            append_images=[second],
            duration=100,
            loop=0,
        )

        document = storage.save(
            "animated.png",
            BytesIO(stream.getvalue()),
        )

    processor = ImageProcessor(ProcessingSettings(), storage)

    with pytest.raises(InvalidDocumentError, match="Animated"):
        _ = processor.process(
            storage.get_path(document.storage_path),
            document.storage_path,
        )


def test_thumbnail_generation_is_repeatable(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    content = create_image_content("JPEG", (600, 300))
    document = storage.save("sample.jpg", BytesIO(content))

    processor = ImageProcessor(ProcessingSettings(), storage)
    source = storage.get_path(document.storage_path)

    first = processor.process(source, document.storage_path)
    second = processor.process(source, document.storage_path)

    assert first.thumbnail_storage_path == second.thumbnail_storage_path

    assert source.read_bytes() == content
    assert len(list(tmp_path.iterdir())) == 2


def test_thumbnail_respects_exif_orientation(
    storage: LocalFileStorage,
) -> None:
    with (
        Image.new("RGB", (400, 200), color="blue") as image,
        BytesIO() as stream,
    ):
        exif = image.getexif()
        exif[274] = 6

        image.save(
            stream,
            format="JPEG",
            exif=exif,
        )

        document = storage.save(
            "rotated.jpg",
            BytesIO(stream.getvalue()),
        )

    processor = ImageProcessor(ProcessingSettings(), storage)

    result = processor.process(
        storage.get_path(document.storage_path),
        document.storage_path,
    )

    assert (result.width, result.height) == (400, 200)
    assert (result.thumbnail_width, result.thumbnail_height) == (128, 256)


def test_thumbnail_can_be_deleted(
    storage: LocalFileStorage,
) -> None:
    content = create_image_content("PNG", (80, 40))
    document = storage.save("sample.png", BytesIO(content))

    processor = ImageProcessor(ProcessingSettings(), storage)

    result = processor.process(
        storage.get_path(document.storage_path),
        document.storage_path,
    )

    storage.delete_thumbnail(result.thumbnail_storage_path)
    storage.delete_thumbnail(result.thumbnail_storage_path)

    assert not storage.get_thumbnail_path(
        result.thumbnail_storage_path,
    ).exists()

    assert storage.get_path(document.storage_path).is_file()


def test_unsafe_thumbnail_key_is_rejected(
    storage: LocalFileStorage,
) -> None:
    with pytest.raises(InvalidStoragePathError):
        _ = storage.get_thumbnail_path("../outside.png")


def test_thumbnail_symbolic_link_is_rejected(
    storage: LocalFileStorage,
    tmp_path: Path,
) -> None:
    target = tmp_path / "protected.txt"
    _ = target.write_bytes(b"protected")

    key = f"thumbnail-{uuid4()}.png"
    link = tmp_path / key
    link.symlink_to(target)

    with pytest.raises(InvalidStoragePathError):
        _ = storage.get_thumbnail_path(key)

    assert target.read_bytes() == b"protected"


def test_pdf_cannot_receive_image_thumbnail(
    storage: LocalFileStorage,
) -> None:
    with pytest.raises(InvalidStoragePathError):
        _ = storage.save_thumbnail(
            f"{uuid4()}.pdf",
            b"thumbnail",
        )


def test_missing_image_remains_technical_failure(
    storage: LocalFileStorage,
) -> None:
    key = f"{uuid4()}.png"
    processor = ImageProcessor(ProcessingSettings(), storage)

    with pytest.raises(FileNotFoundError):
        _ = processor.process(storage.get_path(key), key)
