from __future__ import annotations

import pytest

from domain.sheets.cells import Cell, RowFormat, Sheet
from domain.sheets.references import MAX_ROW, Area, parse_cell
from domain.sheets.styles import CellStyle
from domain.sheets.summary import Summary, summarize, summary_text
from paths import FIXTURES_DIR
from services.ooxml.package import read_package
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.workbook_reader import read_shared_strings, read_workbook_info
from tests.fixtures.measured import STATUS

PACKAGE = read_package((FIXTURES_DIR / "reading.xlsx").read_bytes())
INFO = read_workbook_info(PACKAGE)
STRINGS = read_shared_strings(PACKAGE)
SHEETS = {info.name: read_sheet(PACKAGE.parts[info.part].data, *STRINGS) for info in INFO.sheets}


def area_of(text: str) -> Area:
    return Area(1, 1, 1, 16_384) if text == "1:1" else Area.parse(text)


def bar_of(sheet: Sheet, area: Area, active: str | None) -> list[str]:
    """Lo que saldría en la barra, escrito como lo lee el juez."""
    found = summarize(sheet, area)
    row, column = parse_cell(active) if active else (area.top, area.left)
    style = INFO.styles[sheet.style_at(row, column)]
    texts = {
        "Promedio": summary_text(found.average, style),
        "Recuento": None if found.count is None else str(found.count),
        "Suma": summary_text(found.total, style),
    }
    return [f"{name} {text}" for name, text in texts.items() if text is not None]


@pytest.mark.parametrize(("name", "area", "active", "bar"), STATUS["bar"])
def test_says_what_excel_says(name, area, active, bar):
    assert bar_of(SHEETS[name], area_of(area), active) == bar


def test_bank_covers_what_matters():
    assert len(STATUS["bar"]) >= 74


def test_rows_hidden_by_default_do_not_count():
    sheet = Sheet(rows={1: {1: Cell(1.0)}, 2: {1: Cell(2.0)}, 3: {1: Cell(4.0)}})
    sheet.rows_hidden_by_default = True
    sheet.row_formats = {1: RowFormat(height=15.0), 3: RowFormat(height=15.0)}
    assert summarize(sheet, Area(1, 1, MAX_ROW, 1)) == Summary(2, 5.0, 2.5)


def test_dates_from_1904_show_the_day_the_book_means():
    date = CellStyle(number_format_id=14, number_format="mm-dd-yy", number_format_is_builtin=True)
    assert summary_text(1.0, date) == "1/01/1900"
    assert summary_text(1.0, date, uses_1904=True) == "2/01/1904"


def test_a_small_total_that_is_not_an_error_stays():
    sheet = Sheet(rows={row: {1: Cell(value)} for row, value in enumerate((1.0, -1.0, 1e-9), 1)})
    assert summary_text(summarize(sheet, Area(1, 1, 3, 1)).total, CellStyle()) == "0,000000001"
