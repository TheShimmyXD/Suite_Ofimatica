"""Filtrar en el libro abierto: lo que se rechaza y lo que queda alrededor."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from app.line_sizes import LineSize
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.editing import EditError
from domain.sheets.filtering import Comparison, Condition, Conditions
from domain.sheets.references import MAX_COLUMN, Area
from paths import FIXTURES_DIR
from services.files.workbook_files import WorkbookFileError
from services.ooxml.package import read_package
from tests.fixtures.excel_sorting import with_filter

OVER_15 = Conditions((Condition(Comparison.GREATER, "15"),))
CELL = Area.parse("B4")


@pytest.fixture
def book() -> OpenWorkbook:
    return open_workbook(FIXTURES_DIR / "sorting.xlsx")


def changed_book(folder: Path, name: str, part: str, old: bytes, new: bytes) -> OpenWorkbook:
    package = read_package((FIXTURES_DIR / name).read_bytes())
    data = package.parts[part].data
    assert old in data
    package.parts[part] = replace(package.parts[part], data=data.replace(old, new, 1))
    (folder / name).write_bytes(package.to_bytes())
    return open_workbook(folder / name)


@pytest.mark.parametrize("column", [0, 8])
def test_only_a_column_of_the_list_filters(book, column):
    with pytest.raises(EditError, match="columna de la lista"):
        book.filter_column(0, CELL, column, OVER_15)
    assert book.filter_at(0, CELL).saved is None


@pytest.mark.parametrize("act", ["clear_filters", "reapply_filter"])
def test_without_arrows_there_is_nothing_to_apply(book, act):
    with pytest.raises(EditError, match="ningún filtro"):
        getattr(book, act)(0, CELL)


def test_a_list_that_crosses_a_table_is_refused():
    book = open_workbook(FIXTURES_DIR / "table.xlsx")
    with pytest.raises(EditError, match="tabla"):
        book.toggle_filter(0, Area.parse("C5:F7"))


def test_a_table_without_heading_has_no_place_for_arrows(tmp_path):
    book = changed_book(
        tmp_path, "table.xlsx", "xl/tables/table1.xml", b'<autoFilter ref="B3:D7"/>', b""
    )
    table = book.filter_at(0, Area.parse("C5")).table
    book.sheet(0).tables[0] = replace(table, header_rows=0)
    with pytest.raises(EditError, match="encabezado"):
        book.toggle_filter(0, Area.parse("C5"))


def test_a_broken_filter_is_told_without_its_details(tmp_path):
    path = tmp_path / "roto.xlsx"
    path.write_bytes(
        with_filter("A1:G9", 0, '<dateGroupItem dateTimeGrouping="siglo"/>').to_bytes()
    )
    with pytest.raises(WorkbookFileError, match="filtro de Hoja1"):
        open_workbook(path).filter_at(0, CELL)


def test_the_filtered_range_is_the_one_of_the_arrows(book):
    """Al quitarlo queda su nombre oculto, como en Excel, y ese ya no cuenta."""
    change = book.filter_column(0, CELL, 2, OVER_15)
    assert change.area == Area.parse("A1:G9")
    assert book.filtered_areas(0) == [Area.parse("A1:G9")]
    book.toggle_filter(0, CELL)
    assert book.filtered_areas(0) == []
    hidden = book.sheet(0).row_formats[4]
    book.sheet(0).row_formats[4] = replace(hidden, hidden=True)
    assert book.filtered_areas(0) == []


def test_a_filter_that_is_not_applied_still_shows_the_values_it_hides(tmp_path):
    part, old = "xl/worksheets/sheet1.xml", b'<autoFilter ref="H2:I5"/>'
    new = (
        b'<autoFilter ref="H2:I5"><filterColumn colId="1"><colorFilter dxfId="0"/>'
        b"</filterColumn></autoFilter>"
    )
    book = changed_book(tmp_path, "protected.xlsx", part, old, new)
    row = Area(3, 1, 3, MAX_COLUMN)
    book.resize_lines(0, row, LineSize(hidden=True, of_rows=True))
    found = book.column_values(0, Area.parse("I3"), 9).values
    assert [(item.text, item.is_marked) for item in found.texts] == [
        ("1", False),
        ("2", False),
        ("3", False),
    ]


def test_saving_keeps_the_filter(book, tmp_path):
    book.filter_column(0, CELL, 2, OVER_15)
    path = tmp_path / "copia.xlsx"
    path.write_bytes(book.current_package().to_bytes())
    again = open_workbook(path)
    assert again.filter_at(0, CELL) == book.filter_at(0, CELL)
    assert [row for row in range(2, 10) if again.sheet(0).is_row_hidden(row)] == [3, 5, 6, 8]
