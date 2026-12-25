"""Buscar y reemplazar en un libro abierto, contra lo que hizo Excel (finding de excel_sorting.json)."""

import json

import openpyxl
import pytest

from app.calculation import array_areas
from app.finding import find_cells, replace_cells
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import FormulaKind
from domain.sheets.editing import own_formula
from domain.sheets.entry import formula_text
from domain.sheets.finding import Search
from domain.sheets.references import column_letters, parse_cell
from paths import FIXTURES_DIR
from tests.fixtures.excel_sorting import BANK, CELLS

FINDING = json.loads(BANK.read_text("utf-8"))["finding"]
# Con estos formatos se ve lo mismo que vio Excel: el juez los mandó por COM y él los leyó en español.
SAME_LOOK = {"B1": '"$"0.0000', "B3": '"$"0.0000', "B5": "0.0"}
# La suite muestra SUM y NA donde Excel mostraba SUMA y NOD (D-12): van en su propia prueba.
NAMED = {"B3", "C3"}


@pytest.fixture(scope="module")
def path(tmp_path_factory):
    book = openpyxl.Workbook()
    sheet = book.active
    for place, (value, number_format) in CELLS.items():
        sheet[place] = value
        sheet[place].number_format = SAME_LOOK.get(place, number_format) or "General"
    sheet.row_dimensions[9].hidden = True
    for letter in "ABC":
        sheet.column_dimensions[letter].width = 30
    path = tmp_path_factory.mktemp("finding") / "finding.xlsx"
    book.save(path)
    return path


@pytest.fixture
def book(path) -> OpenWorkbook:
    book = open_workbook(path)
    book.recalculate()
    return book


def places(spots) -> list[str]:
    return [f"{column_letters(column)}{row}" for row, column in spots]


def content_of(book: OpenWorkbook, place: str):
    spot = parse_cell(place)
    formula = own_formula(book.sheet(0), *spot)
    cell = book.sheet(0).cell(*spot)
    return f"={formula.text}" if formula else cell and cell.value


@pytest.mark.parametrize(("what", "look", "whole", "exact", "wanted"), FINDING["finds"])
def test_finds_the_same_cells_as_excel(book, what, look, whole, exact, wanted):
    search, in_values = Search(what, whole, exact), look == "valores"
    found = places(find_cells(book._content, 0, search, in_values=in_values))
    skipped = set() if in_values else NAMED
    assert [p for p in found if p not in skipped] == [p for p in wanted if p not in skipped]


@pytest.mark.parametrize(("what", "new", "whole", "exact", "changes"), FINDING["replaces"])
def test_replaces_the_same_as_excel(book, what, new, whole, exact, changes):
    replace_cells(book._content, 0, Search(what, whole, exact), new)
    wanted = {
        place: changes.get(place, start)[0]
        for place, start in FINDING["start"].items()
        if place not in NAMED
    }
    assert {place: content_of(book, place) for place in wanted} == wanted


def test_names_are_the_ones_the_bar_shows(book):
    """D-12: la barra de la suite dice SUM y NA; la de Excel en español, SUMA y NOD."""
    assert places(find_cells(book._content, 0, Search("SUM("))) == ["B3"]
    assert find_cells(book._content, 0, Search("SUMA(")) == []
    replace_cells(book._content, 0, Search("SUM("), "MAX(")
    assert content_of(book, "B3") == "=MAX(B1:B2)"


def test_a_formula_that_would_break_stops_the_rest(book):
    done = replace_cells(book._content, 0, Search("a*"), "z")
    assert places([done.stopped_at]) == ["C4"]
    assert content_of(book, "A9") == "casa oculta"


def test_only_where_it_is_allowed(book):
    done = replace_cells(book._content, 0, Search("casa"), "hogar", {(2, 1)})
    assert done.count == 1
    assert [content_of(book, place) for place in ("A1", "A2")] == ["Casa", "hogar grande"]


def test_undoing_leaves_everything_as_it_was(book):
    before = {place: content_of(book, place) for place in CELLS}
    done = replace_cells(book._content, 0, Search("?"), "z")
    book.put_back(0, done.change.before)
    assert {place: content_of(book, place) for place in CELLS} == before


def test_the_mark_of_a_text_is_not_looked_for_and_stays(book):
    """Medido en Excel el 2026-12-25 con '12, '=1+1 y 12."""
    contents = {(20, 1): ("12", None), (21, 1): ("=1+1", None), (22, 1): (12.0, None)}
    book.change_cells(0, contents)
    whole = find_cells(book._content, 0, Search("12", whole=True))
    assert {"A20", "A22"} <= set(places(whole))
    assert not {"A20", "A21"} & set(places(find_cells(book._content, 0, Search("'"))))
    replace_cells(book._content, 0, Search("1"), "4", {*contents})
    assert [content_of(book, place) for place in ("A20", "A21", "A22")] == ["42", "=4+4", 42.0]
    assert own_formula(book.sheet(0), 21, 1) is None


def test_a_merged_number_has_the_width_of_all_its_columns(tmp_path):
    made = openpyxl.Workbook()
    sheet = made.active
    sheet["A1"], sheet["A2"] = 123456789, 123456789
    sheet.column_dimensions["A"].width = 4
    sheet.merge_cells("A1:C1")
    made.save(tmp_path / "libro.xlsx")
    content = open_workbook(tmp_path / "libro.xlsx")._content
    assert places(find_cells(content, 0, Search("123456789"), in_values=True)) == ["A1"]


def test_what_is_seen_is_what_fits(tmp_path):
    """Medido en Excel el 2026-12-25: ni la columna oculta ni el número que no cabe."""
    made = openpyxl.Workbook()
    sheet = made.active
    sheet["A1"], sheet["B1"], sheet["C1"] = "ab", "ab", 123456789
    sheet["C1"].number_format = "0"
    sheet.column_dimensions["B"].hidden = True
    sheet.column_dimensions["C"].width = 2
    made.save(tmp_path / "libro.xlsx")
    content = open_workbook(tmp_path / "libro.xlsx")._content
    assert places(find_cells(content, 0, Search("ab"))) == ["A1", "B1"]
    assert places(find_cells(content, 0, Search("ab"), in_values=True)) == ["A1"]
    assert find_cells(content, 0, Search("123456789"), in_values=True) == []
    assert places(find_cells(content, 0, Search("#"), in_values=True)) == ["C1"]


def test_an_array_is_told_and_left_alone():
    book = open_workbook(FIXTURES_DIR / "formulas.xlsx")
    index, area = next(
        (index, area)
        for index in range(len(book.info.sheets))
        for area in array_areas(book.sheet(index))
        if area.top != area.bottom or area.left != area.right
    )
    done = replace_cells(book._content, index, Search("*"), "z", {(area.top, area.left)})
    assert (done.change, done.count, done.arrays) == (None, 0, ((area.top, area.left),))


def test_what_is_typed_brings_its_format(book):
    replace_cells(book._content, 0, Search("casa", whole=True), "50%")
    cell = book.sheet(0).cell(1, 1)
    assert (cell.value, book.info.styles[cell.style].number_format) == (0.5, "0%")


def test_a_formula_of_a_group_is_found_by_its_own_text():
    """El archivo guarda el texto solo en la primera celda del grupo."""
    book = open_workbook(FIXTURES_DIR / "formulas.xlsx")
    index, spot, text = next(
        (index, (row, column), own_formula(sheet, row, column).text)
        for index in range(len(book.info.sheets))
        for sheet in [book.sheet(index)]
        for row, cells in sheet.rows.items()
        for column, cell in cells.items()
        if cell.formula and cell.formula.kind is FormulaKind.SHARED and not cell.formula.text
    )
    assert spot in find_cells(book._content, index, Search(formula_text(text), whole=True))
