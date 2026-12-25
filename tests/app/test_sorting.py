"""Ordenar desde el escritorio: deshacer, lo que va con las filas y lo que no se puede."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.desk import WorkbookDesk
from app.sorting import SortOrder
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Cell, Formula, FormulaKind
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from domain.sheets.sorting import SortKey
from paths import FIXTURES_DIR
from services.ooxml.package import Package, read_package

BOOK = FIXTURES_DIR / "sorting.xlsx"
SHEET = "xl/worksheets/sheet1.xml"
TABLE = "xl/tables/table1.xml"
LIST = Area.parse("A1:G9")


@pytest.fixture
def book() -> OpenWorkbook:
    book = open_workbook(BOOK)
    book.recalculate()
    return book


def opened_with(tmp_path, old: str, new: str) -> OpenWorkbook:
    package = read_package(BOOK.read_bytes())
    part = package.parts[SHEET]
    assert part.data.count(old.encode()) == 1
    data = part.data.replace(old.encode(), new.encode())
    target = tmp_path / "libro.xlsx"
    target.write_bytes(Package({**package.parts, SHEET: replace(part, data=data)}).to_bytes())
    return open_workbook(target)


def names(book: OpenWorkbook) -> list[object]:
    return [book.sheet(0).cell(row, 1).value for row in range(2, 10)]


def test_the_window_can_undo_and_redo_it():
    desk = WorkbookDesk()
    desk.open(BOOK)
    desk.recalculate()
    before = [cell.text for cell in desk.cells(0, LIST)]
    edited = desk.change(
        0, lambda book: book.sort_by_cell(0, Area.parse("B4"), (4, 2), descends=False)
    )
    assert (edited.sheet, edited.area, edited.annotated) == (0, Area.parse("B4"), True)
    # Hoja2 lee la lista: también cambia.
    assert edited.sheets == [0, 1]
    after = [cell.text for cell in desk.cells(0, LIST)]
    assert after != before
    desk.undo()
    assert [cell.text for cell in desk.cells(0, LIST)] == before
    assert not desk.current().state.unsaved
    desk.redo()
    assert [cell.text for cell in desk.cells(0, LIST)] == after


def test_sorting_what_is_sorted_changes_nothing(book):
    order = SortOrder(LIST, [SortKey(1)], has_heading=True)
    assert not book.sort_rows(0, order).is_empty
    assert book.sort_rows(0, order).is_empty


def test_a_list_with_only_its_heading_stays(book):
    order = SortOrder(Area.parse("A1:G1"), [SortKey(1)], has_heading=True)
    assert book.sort_rows(0, order).is_empty
    assert not book.has_changes


def test_a_link_on_several_rows_follows_each_one(tmp_path):
    # G4:G5 son uva (20) y ñame (10).
    book = opened_with(tmp_path, '<hyperlink ref="G5"', '<hyperlink ref="G4:G5"')
    book.recalculate()
    book.sort_rows(0, SortOrder(LIST, [SortKey(1)], has_heading=True))
    linked = {
        row
        for link in book.annotations.of_sheet(0).links
        for row in range(link.area.top, link.area.bottom + 1)
    }
    assert {names(book)[row - 2] for row in linked} == {"uva", "ñame"}


def test_a_link_stays_whole_if_its_rows_do_not_move(tmp_path):
    book = opened_with(tmp_path, '<hyperlink ref="G5"', '<hyperlink ref="G4:G5"')
    book.recalculate()
    # Ya está de menor a mayor por la columna E.
    book.sort_rows(0, SortOrder(LIST, [SortKey(5)], has_heading=True))
    linked = {
        row
        for link in book.annotations.of_sheet(0).links
        for row in range(link.area.top, link.area.bottom + 1)
    }
    assert linked == {4, 5}


def test_an_array_of_one_cell_changes_place_with_a_plain_formula(book):
    one = Formula("SUM(B2:C2)", FormulaKind.ARRAY, Area.parse("H2"))
    book.change_cells(0, {(2, 8): (one, None), (3, 8): (Formula("B3+1"), None)})
    area = Area.parse("A2:H3")
    change = book.sort_rows(0, SortOrder(area, [SortKey(1)], has_heading=False))
    sheet = book.sheet(0)
    assert sheet.cell(2, 8).formula == Formula("B2+1")
    assert sheet.cell(3, 8).formula == Formula("SUM(B3:C3)", FormulaKind.ARRAY, Area.parse("H3"))
    book.put_back(0, change.before)
    assert sheet.cell(2, 8).formula == one


def test_what_cannot_be_written_leaves_the_list_as_it_was(book):
    sheet = book.sheet(0)
    one = Formula("SUM(B2:C2)", FormulaKind.ARRAY, Area.parse("H2"))
    book.change_cells(0, {(2, 8): (one, None)})
    sheet.rows[3][8] = Cell(1.0, Formula("", FormulaKind.DATA_TABLE, Area.parse("H3")))
    before, merged = {row: dict(cells) for row, cells in sheet.rows.items()}, list(sheet.merged)
    with pytest.raises(EditError):
        book.sort_rows(0, SortOrder(Area.parse("A2:H3"), [SortKey(1)], has_heading=False))
    assert {row: dict(cells) for row, cells in sheet.rows.items()} == before
    assert sheet.merged == merged


# Medido en Excel sobre table.xlsx: qué se elige, la celda activa y qué anota en la tabla.
TABLE_SORTS = [
    ("C5", (5, 3), "C5:C7"),
    ("B4:D6", (4, 2), "B4:B7"),
    ("C4:C6", (4, 3), "C4:C7"),
]


@pytest.mark.parametrize(("place", "active", "noted"), TABLE_SORTS)
def test_the_button_sorts_the_whole_table_and_notes_it_there(place, active, noted):
    book = open_workbook(FIXTURES_DIR / "table.xlsx")
    book.recalculate()
    before = book.current_package()
    change = book.sort_by_cell(0, Area.parse(place), active, descends=True)
    assert [book.sheet(0).cell(row, 3).value for row in range(4, 8)] == [700, 600, 500, 400]
    assert book.sheet(0).cell(8, 2).value == "Total"
    after = book.current_package()
    text = after.parts[TABLE].data.decode()
    order = f'<sortState ref="B4:D7"><sortCondition descending="1" ref="{noted}"/></sortState>'
    assert f"{order}<tableColumns" in text
    assert b"sortState" not in after.parts[SHEET].data
    again = book.sort_by_cell(0, Area.parse("B4"), (4, 2), descends=False)
    assert book.current_package().parts[TABLE].data.decode().count("<sortState") == 1
    book.put_back(0, again.before)
    book.put_back(0, change.before)
    assert book.current_package().parts[TABLE] == before.parts[TABLE]


def test_no_row_changes_its_height(book):
    # El texto que se parte está en la fila 7 y va a otra; Excel no vuelve a medir ninguna.
    before = dict(book.sheet(0).row_formats)
    book.sort_rows(0, SortOrder(LIST, [SortKey(1)], has_heading=True))
    assert book.sheet(0).row_formats == before


def test_sorting_a_table_with_the_box_notes_it_in_the_sheet():
    book = open_workbook(FIXTURES_DIR / "table.xlsx")
    book.recalculate()
    package = book.current_package()
    change = book.sort_rows(
        0, SortOrder(Area.parse("B4:D7"), [SortKey(3, True)], has_heading=False)
    )
    amounts = [book.sheet(0).cell(row, 3).value for row in range(4, 8)]
    assert amounts == sorted(amounts, reverse=True)
    assert not change.is_empty
    assert b'<sortState ref="B4:D7">' in book.current_package().parts[SHEET].data
    assert book.current_package().parts[TABLE] == package.parts[TABLE]


def test_there_must_be_something_to_sort(book):
    with pytest.raises(EditError, match="no hay una lista"):
        book.sort_by_cell(0, Area.parse("P5"), (5, 16), descends=False)


@pytest.mark.parametrize(("place", "inside"), [("A1:G9", True), ("A20:C22", False)])
def test_the_button_notes_the_order_in_the_filter_of_that_list(tmp_path, place, inside):
    book = opened_with(tmp_path, "</sheetData>", f'</sheetData><autoFilter ref="{place}"/>')
    book.recalculate()
    book.sort_by_cell(0, Area.parse("B4"), (4, 2), descends=False)
    text = book.current_package().parts[SHEET].data.decode()
    noted = '<sortState ref="A2:G9"><sortCondition ref="B4:B9"/></sortState>'
    filtered = f'<autoFilter ref="{place}">{noted}</autoFilter>'
    assert (filtered if inside else f'<autoFilter ref="{place}"/>{noted}') in text


def test_from_the_totals_row_the_note_stays_in_the_data():
    book = open_workbook(FIXTURES_DIR / "table.xlsx")
    book.recalculate()
    book.sort_by_cell(0, Area.parse("C8"), (8, 3), descends=True)
    assert [book.sheet(0).cell(row, 3).value for row in range(4, 8)] == [700, 600, 500, 400]
    # Sin medir en Excel: aquí basta con que el rango exista.
    assert b'descending="1" ref="C7"/>' in book.current_package().parts[TABLE].data
