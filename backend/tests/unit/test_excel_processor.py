from pathlib import Path

import pytest
from openpyxl import Workbook

from backend.application.processing.excel import ExcelProcessor
from backend.core.config import ProcessingSettings
from backend.domain.exceptions import (
    EmptyWorkbookError,
    InvalidDocumentError,
    ProcessingLimitExceededError,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def workbook_path(tmp_path: Path) -> Path:
    path = tmp_path / "sample.xlsx"
    workbook = Workbook()

    try:
        sales = workbook.create_sheet("Sales")
        sales.append(["Product", "Price"])
        sales.append(["Laptop", 850])
        sales.append(["Monitor", 250])

        inventory = workbook.create_sheet("Inventory")
        inventory.append(["Product", "Quantity", "Available"])
        inventory.append(["Laptop", 0, False])

        default_sheet = workbook["Sheet"]
        workbook.remove(default_sheet)

        workbook.save(path)
    finally:
        workbook.close()

    return path


def test_excel_extracts_worksheet_summaries(
    workbook_path: Path,
) -> None:
    processor = ExcelProcessor(ProcessingSettings())

    result = processor.process(workbook_path)

    assert result.document_type == "EXCEL"
    assert result.worksheet_count == 2

    assert result.worksheets[0].name == "Sales"
    assert result.worksheets[0].rows == 3
    assert result.worksheets[0].columns == 2

    assert result.worksheets[1].name == "Inventory"
    assert result.worksheets[1].rows == 2
    assert result.worksheets[1].columns == 3


def test_excel_counts_sparse_rows_and_formulas(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sparse.xlsx"
    workbook = Workbook()

    try:
        sheet = workbook["Sheet"]

        sheet["A1"] = 0
        sheet["D4"] = False
        sheet["B6"] = "=1+1"

        workbook.save(path)
    finally:
        workbook.close()

    result = ExcelProcessor(ProcessingSettings()).process(path)

    assert result.worksheets[0].rows == 3
    assert result.worksheets[0].columns == 4


def test_excel_preserves_empty_worksheet(
    workbook_path: Path,
) -> None:
    processor = ExcelProcessor(ProcessingSettings())

    result = processor.process(workbook_path)

    assert result.worksheet_count == 2

    # A separate workbook containing an empty sheet and a populated sheet.
    workbook = Workbook()

    try:
        populated = workbook.create_sheet("Data")
        populated.append(["value"])

        workbook.save(workbook_path)
    finally:
        workbook.close()

    result = processor.process(workbook_path)

    assert result.worksheet_count == 2
    assert result.worksheets[0].rows == 0
    assert result.worksheets[0].columns == 0


def test_empty_workbook_is_rejected(
    tmp_path: Path,
) -> None:
    path = tmp_path / "empty.xlsx"
    workbook = Workbook()

    try:
        workbook.save(path)
    finally:
        workbook.close()

    processor = ExcelProcessor(ProcessingSettings())

    with pytest.raises(EmptyWorkbookError):
        _ = processor.process(path)


def test_invalid_workbook_is_rejected(
    tmp_path: Path,
) -> None:
    path = tmp_path / "invalid.xlsx"
    _ = path.write_bytes(b"Not an Excel workbook")

    processor = ExcelProcessor(ProcessingSettings())

    with pytest.raises(InvalidDocumentError):
        _ = processor.process(path)


@pytest.mark.parametrize(
    ("field", "limit", "message"),
    [
        ("max_excel_rows", 4, "row inspection limit"),
        ("max_excel_columns", 2, "column inspection limit"),
        ("max_excel_cells", 4, "cell inspection limit"),
    ],
)
def test_excel_processing_limits(
    workbook_path: Path,
    field: str,
    limit: int,
    message: str,
) -> None:
    settings = ProcessingSettings()
    setattr(settings, field, limit)

    processor = ExcelProcessor(settings)

    with pytest.raises(
        ProcessingLimitExceededError,
        match=message,
    ):
        _ = processor.process(workbook_path)


def test_excel_accepts_exact_inspection_limits(
    workbook_path: Path,
) -> None:
    settings = ProcessingSettings(
        max_excel_rows=5,
        max_excel_columns=3,
        max_excel_cells=12,
    )

    result = ExcelProcessor(settings).process(workbook_path)

    assert result.worksheet_count == 2


def test_missing_workbook_remains_technical_failure(
    tmp_path: Path,
) -> None:
    processor = ExcelProcessor(ProcessingSettings())

    with pytest.raises(FileNotFoundError):
        _ = processor.process(tmp_path / "missing.xlsx")
