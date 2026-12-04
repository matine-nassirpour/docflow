from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.core.config import StorageSettings

pytestmark = pytest.mark.unit


def test_storage_default_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    working_directory = tmp_path / "backend"
    working_directory.mkdir()
    monkeypatch.chdir(working_directory)

    for variable in (
        "STORAGE_ROOT_PATH",
        "STORAGE_MAX_UPLOAD_SIZE_BYTES",
        "STORAGE_MAX_XLSX_UNCOMPRESSED_SIZE_BYTES",
        "STORAGE_MAX_XLSX_ENTRIES",
        "STORAGE_CHUNK_SIZE_BYTES",
    ):
        monkeypatch.delenv(variable, raising=False)

    settings = StorageSettings()

    assert settings.root_path == Path("var/docflow/storage")
    assert settings.max_upload_size_bytes == 10 * 1024 * 1024
    assert settings.max_xlsx_uncompressed_size_bytes == 50 * 1024 * 1024
    assert settings.max_xlsx_entries == 2000
    assert settings.chunk_size_bytes == 64 * 1024


def test_storage_environment_overrides(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("STORAGE_ROOT_PATH", str(tmp_path))
    monkeypatch.setenv("STORAGE_MAX_UPLOAD_SIZE_BYTES", "1024")
    monkeypatch.setenv(
        "STORAGE_MAX_XLSX_UNCOMPRESSED_SIZE_BYTES",
        "2048",
    )
    monkeypatch.setenv("STORAGE_MAX_XLSX_ENTRIES", "20")
    monkeypatch.setenv("STORAGE_CHUNK_SIZE_BYTES", "128")

    settings = StorageSettings()

    assert settings.root_path == tmp_path
    assert settings.max_upload_size_bytes == 1024
    assert settings.max_xlsx_uncompressed_size_bytes == 2048
    assert settings.max_xlsx_entries == 20
    assert settings.chunk_size_bytes == 128


@pytest.mark.parametrize(
    "variable",
    [
        "STORAGE_MAX_UPLOAD_SIZE_BYTES",
        "STORAGE_MAX_XLSX_UNCOMPRESSED_SIZE_BYTES",
        "STORAGE_MAX_XLSX_ENTRIES",
        "STORAGE_CHUNK_SIZE_BYTES",
    ],
)
@pytest.mark.parametrize("value", ["0", "-1"])
def test_storage_rejects_invalid_limits(
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
    value: str,
) -> None:
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError):
        _ = StorageSettings()
