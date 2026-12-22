"""El libro abierto en la ventana: pestañas, medidas y celdas de un rango."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.desk import Band, DeskError, WorkbookDesk
from app.workbooks import WorkbookFileError
from domain.sheets.cells import ColumnFormat, RowFormat
from domain.sheets.references import Area
from domain.sheets.workbook import Visibility
from paths import FIXTURES_DIR


@pytest.fixture
def desk() -> WorkbookDesk:
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "cells.xlsx")
    return desk


def test_nothing_is_open_at_first():
    desk = WorkbookDesk()
    assert desk.current() is None
    with pytest.raises(DeskError, match="No hay un libro"):
        desk.layout(0)


def test_failed_open_keeps_the_previous_book(desk, tmp_path):
    with pytest.raises(WorkbookFileError):
        desk.open(tmp_path / "missing.xlsx")
    assert desk.current().name == "cells.xlsx"


def test_hidden_sheets_have_no_tab_and_the_rest_keep_their_index():
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "formulas.xlsx")
    book = desk._book
    first, second = book.info.sheets
    book.info = replace(book.info, sheets=(replace(first, visibility=Visibility.HIDDEN), second))
    assert [(tab.index, tab.name) for tab in desk.current().tabs] == [(1, "Hoja2")]


def test_cells_have_text_and_kind(desk):
    cells = {(c.row, c.column): (c.text, c.kind) for c in desk.cells(0, Area.parse("A1:C4"))}
    assert cells[1, 1] == ("Inventario", "text")
    assert cells[3, 2] == ("3,5", "number")
    assert cells[4, 3] == ("VERDADERO", "logical")
    # Una celda guardada sin contenido no viaja.
    assert (1, 2) not in cells


def test_huge_area_is_rejected(desk):
    with pytest.raises(DeskError, match="demasiado grande"):
        desk.cells(0, Area.parse("A1:XFD1048576"))


@pytest.mark.parametrize("index", [-1, 9])
def test_unknown_sheet_is_rejected(desk, index):
    with pytest.raises(DeskError, match="no tiene esa hoja"):
        desk.layout(index)


def test_layout_hides_and_sizes_rows_and_columns(desk):
    sheet = desk._book.sheet(0)
    sheet.row_formats = {5: RowFormat(height=30), 2: RowFormat(hidden=True), 7: RowFormat(style=3)}
    sheet.column_formats = [
        ColumnFormat(4, 6, width=20.7109375),
        ColumnFormat(1, 2, hidden=True, width=9),
    ]
    layout = desk.layout(0)
    assert layout.row_bands == [Band(2, 2, 0), Band(5, 5, 40)]
    assert layout.column_bands == [Band(1, 2, 0), Band(4, 6, 145)]
    assert (layout.rows, layout.columns) == (4, 3)


def test_recalculate_says_which_sheets_changed():
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "cells.xlsx")
    assert desk.recalculate() == []
