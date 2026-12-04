from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.core.config import ProcessingSettings

pytestmark = pytest.mark.unit

PROCESSING_VARIABLES = (
    "PROCESSING_MAX_EXCEL_ROWS",
    "PROCESSING_MAX_EXCEL_COLUMNS",
    "PROCESSING_MAX_EXCEL_CELLS",
    "PROCESSING_MAX_PDF_PAGES",
    "PROCESSING_MAX_PDF_PREVIEW_CHARS",
    "PROCESSING_MAX_PDF_METADATA_CHARS",
    "PROCESSING_MAX_IMAGE_PIXELS",
    "PROCESSING_THUMBNAIL_SIZE",
)


def test_processing_defaults(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    working_directory = tmp_path / "backend"
    working_directory.mkdir()
    monkeypatch.chdir(working_directory)

    for variable in PROCESSING_VARIABLES:
        monkeypatch.delenv(variable, raising=False)

    settings = ProcessingSettings()

    assert settings.max_excel_rows == 10_000
    assert settings.max_excel_columns == 256
    assert settings.max_excel_cells == 1_000_000
    assert settings.max_pdf_pages == 100
    assert settings.max_pdf_preview_chars == 5000
    assert settings.max_pdf_metadata_chars == 1000
    assert settings.max_image_pixels == 20_000_000
    assert settings.thumbnail_size == 256


@pytest.mark.parametrize("variable", PROCESSING_VARIABLES)
@pytest.mark.parametrize("value", ["0", "-1"])
def test_processing_rejects_invalid_limits(
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
    value: str,
) -> None:
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError):
        _ = ProcessingSettings()


def test_processing_environment_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PROCESSING_MAX_EXCEL_ROWS", "500")
    monkeypatch.setenv("PROCESSING_MAX_PDF_PAGES", "25")
    monkeypatch.setenv("PROCESSING_THUMBNAIL_SIZE", "128")

    settings = ProcessingSettings()

    assert settings.max_excel_rows == 500
    assert settings.max_pdf_pages == 25
    assert settings.thumbnail_size == 128


def test_thumbnail_size_has_upper_bound() -> None:
    with pytest.raises(ValidationError):
        _ = ProcessingSettings(thumbnail_size=1025)
