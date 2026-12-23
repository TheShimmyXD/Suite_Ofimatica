"""El libro abierto en la ventana: pestañas, medidas y celdas de un rango."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.cell_look import LineView
from app.desk import CellView, DeskError, WorkbookDesk
from app.sheet_layout import Band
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
    book = desk._book._content
    first, second = book.info.sheets
    book.info = replace(book.info, sheets=(replace(first, visibility=Visibility.HIDDEN), second))
    assert [(tab.index, tab.name) for tab in desk.current().tabs] == [(1, "Hoja2")]


def test_cells_have_text_and_kind(desk):
    cells = {(c.row, c.column): (c.text, c.kind) for c in desk.cells(0, Area.parse("A1:C4"))}
    assert cells[1, 1] == ("Inventario", "text")
    assert cells[3, 2] == ("3,5", "number")
    # En una columna de 80 píxeles Excel tampoco muestra VERDADERO, que pide 81.
    assert cells[4, 3] == ("##########", "logical")
    # Sin contenido viaja si tiene estilo: puede llevar relleno o bordes.
    assert cells[1, 2] == ("", "empty")
    assert (4, 4) not in cells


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


@pytest.fixture
def styled() -> WorkbookDesk:
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "styles.xlsx")
    return desk


def cell_at(desk: WorkbookDesk, reference: str) -> CellView:
    [found] = desk.cells(0, Area.parse(f"{reference}:{reference}"))
    return found


def test_layout_has_frozen_panes_styles_and_grid(styled):
    layout = styled.layout(0)
    assert (layout.frozen_rows, layout.frozen_columns, layout.shows_grid) == (2, 1, True)
    band = layout.row_styles[0]
    assert (band.first, band.last) == (25, 25)
    assert [(b.first, b.last) for b in layout.column_styles] == [(9, 9)]
    assert styled.styles()[band.style].fill == "#fff2cc"
    assert not styled.layout(1).shows_grid


def test_cell_brings_its_style_resolved(styled):
    styles = styled.styles()
    head = styles[cell_at(styled, "A2").style]
    assert (head.fill, head.color, head.bold, head.wrap) == ("#4472c4", "#ffffff", True, True)
    assert head.left == LineView("thin", "#000000")
    gradient = styles[cell_at(styled, "G21").style].gradient
    assert (gradient.degrees, gradient.stops) == (90, ((0, "#ffffff"), (1, "#4472c4")))
    # Una trama se pinta como la mezcla de sus dos colores.
    assert styles[cell_at(styled, "F21").style].fill == "#bfbfbf"


def test_number_format_gives_text_color_and_fill(styled):
    money = cell_at(styled, "E3")
    assert (money.text, money.fill) == (" $ (32.500,00)", (3, " "))
    negative = cell_at(styled, "D13")
    assert (negative.text, negative.color) == ("-1.500", "#ff0000")
    # General se redondea al ancho de la columna y lo demás se vuelve #.
    assert cell_at(styled, "C13").text == "1,2346E+11"
    assert set(cell_at(styled, "G13").text) == {"#"}


def test_merged_cell_has_the_width_of_all_its_columns(desk):
    sheet = desk._book.sheet(0)
    sheet.rows[1][1] = replace(sheet.rows[1][1], value=12345678.0)
    sheet.column_formats = [ColumnFormat(1, 2, width=5)]
    assert cell_at(desk, "A1").text == "12345678"
    sheet.merged = []
    assert cell_at(desk, "A1").text == "#" * 4


def test_recalculate_says_which_sheets_changed():
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "cells.xlsx")
    assert desk.recalculate() == []


def test_layout_brings_the_drawings_and_their_images():
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "drawings.xlsx")
    first = desk.layout(0).drawings[0]
    data, kind = desk.image(first.shapes[0].picture.part)
    assert (data[:4], kind) == (b"\x89PNG", "image/png")


@pytest.mark.parametrize("part", ["xl/media/missing.png", "xl/workbook.xml"])
def test_only_images_are_served(desk, part):
    with pytest.raises(DeskError, match="no puede mostrar esa imagen"):
        desk.image(part)
