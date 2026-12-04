from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, cast
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from backend.application.processing.models import (
    ExcelResult,
    WorksheetResult,
)
from backend.domain.exceptions import (
    EmptyWorkbookError,
    InvalidDocumentError,
    ProcessingLimitExceededError,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from backend.core.config import ProcessingSettings


class ReadOnlySheet(Protocol):
    """Typed boundary for OpenPyXL read-only worksheets."""

    @property
    def title(self) -> str: ...

    def reset_dimensions(self) -> None: ...

    def iter_rows(
        self,
        *,
        values_only: bool,
    ) -> Iterator[tuple[object, ...]]: ...


@dataclass(slots=True)
class InspectionBudget:
    """Counters shared across all worksheets."""

    rows: int = 0
    cells: int = 0


class ExcelProcessor:
    """Inspect XLSX workbooks without loading every cell into memory."""

    def __init__(self, settings: ProcessingSettings) -> None:
        self._settings = settings

    def process(self, path: Path) -> ExcelResult:
        """Extract worksheet summaries from an XLSX document."""
        with path.open("rb") as stream:
            try:
                workbook = load_workbook(
                    stream,
                    read_only=True,
                    data_only=False,
                    keep_links=False,
                )
                try:
                    sheets = [
                        cast("ReadOnlySheet", sheet) for sheet in workbook.worksheets
                    ]
                    return self._inspect_workbook(sheets)
                finally:
                    workbook.close()

            except (
                BadZipFile,
                InvalidFileException,
                ParseError,
                KeyError,
                ValueError,
                IndexError,
                TypeError,
                EOFError,
            ) as exc:
                if isinstance(
                    exc,
                    (ProcessingLimitExceededError, EmptyWorkbookError),
                ):
                    raise

                raise InvalidDocumentError(
                    "Invalid or unreadable XLSX workbook"
                ) from exc

    def _inspect_workbook(
        self,
        sheets: list[ReadOnlySheet],
    ) -> ExcelResult:
        budget = InspectionBudget()
        worksheets = [self._inspect_sheet(sheet, budget) for sheet in sheets]

        if not any(sheet.rows for sheet in worksheets):
            raise EmptyWorkbookError("Workbook does not contain any non-empty cells")

        return ExcelResult(
            worksheet_count=len(worksheets),
            worksheets=worksheets,
        )

    def _inspect_sheet(
        self,
        sheet: ReadOnlySheet,
        budget: InspectionBudget,
    ) -> WorksheetResult:
        sheet.reset_dimensions()

        non_empty_rows = 0
        populated_columns = 0

        for row in sheet.iter_rows(values_only=True):
            self._consume_budget(row, budget)

            last_column = max(
                (
                    index
                    for index, value in enumerate(row, start=1)
                    if value is not None
                ),
                default=0,
            )

            if last_column:
                non_empty_rows += 1
                populated_columns = max(
                    populated_columns,
                    last_column,
                )

        return WorksheetResult(
            name=sheet.title,
            rows=non_empty_rows,
            columns=populated_columns,
        )

    def _consume_budget(
        self,
        row: tuple[object, ...],
        budget: InspectionBudget,
    ) -> None:
        budget.rows += 1
        budget.cells += len(row)

        if budget.rows > self._settings.max_excel_rows:
            raise ProcessingLimitExceededError("Workbook exceeds row inspection limit")

        if len(row) > self._settings.max_excel_columns:
            raise ProcessingLimitExceededError(
                "Worksheet exceeds column inspection limit"
            )

        if budget.cells > self._settings.max_excel_cells:
            raise ProcessingLimitExceededError("Workbook exceeds cell inspection limit")
