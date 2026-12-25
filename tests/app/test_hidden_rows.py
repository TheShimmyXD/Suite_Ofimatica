"""El motor se carga otra vez cuando cambian las filas ocultas, y solo si hace falta."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app import workbooks
from app.line_sizes import LineSize
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import CellError, Formula
from domain.sheets.filtering import ChosenValues
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from tests.fixtures.structured_book import table
from tests.fixtures.xlsx_package import SHEET_TYPE, Book, build_parts, write_book

FIRST_SHEET = (
    '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>clase</t></is></c>'
    '<c r="B1" t="inlineStr"><is><t>monto</t></is></c></row>'
    '<row r="2"><c r="A2" t="inlineStr"><is><t>a</t></is></c><c r="B2"><v>1</v></c></row>'
    '<row r="3"><c r="A3" t="inlineStr"><is><t>b</t></is></c><c r="B3"><v>2</v></c></row>'
    '<row r="4"><c r="A4" t="inlineStr"><is><t>a</t></is></c><c r="B4"><v>4</v></c></row>'
    "</sheetData>"
)
NAMES = '<definedNames><definedName name="Total">SUBTOTAL(109,Hoja1!$B$2:$B$4)</definedName></definedNames>'


@pytest.fixture
def make(tmp_path):
    def build(
        formula: str,
        *,
        saved: str = "",
        names: str = "",
        tail: str = "",
        third: str = "",
        has_table: bool = False,
    ) -> OpenWorkbook:
        """Un libro con la lista en Hoja1 y una fórmula en Hoja2!A1."""
        value = f"<v>{saved}</v>" if saved else ""
        second = f'<sheetData><row r="1"><c r="A1"><f>{formula}</f>{value}</c></row></sheetData>'
        path = tmp_path / "libro.xlsx"
        book = Book([FIRST_SHEET + tail, second, *([third] if third else [])], book_extra=names)
        if has_table:
            book.sheets[0] += '<tableParts count="1"><tablePart r:id="rId1"/></tableParts>'
            book.sheet_rels = [("table", "../tables/table1.xml")]
            columns = ['name="clase"/>', 'name="monto"/>']
            book.parts["xl/tables/table1.xml"] = table(1, "A1:B4", columns)
            book.types["xl/tables/table1.xml"] = f"{SHEET_TYPE}.table+xml"
        write_book(path, build_parts(book))
        return open_workbook(path)

    return build


@pytest.fixture
def loads(monkeypatch):
    """Una entrada por cada vez que se carga el motor."""
    found, load = [], workbooks.load_calculation

    def counted(*arguments):
        found.append(1)
        return load(*arguments)

    monkeypatch.setattr(workbooks, "load_calculation", counted)
    return found


def hide(book: OpenWorkbook, row: int, *, hidden: bool = True) -> None:
    book.resize_lines(0, Area(row, 1, row, MAX_COLUMN), LineSize(hidden=hidden, of_rows=True))


def result(book: OpenWorkbook, row: int = 1, column: int = 1) -> object:
    book.recalculate()
    return book.sheet(1).cell(row, column).value


def test_a_book_without_these_functions_is_loaded_once(make, loads):
    book = make("SUM(Hoja1!B2:B4)")
    assert result(book) == 7
    hide(book, 3)
    assert result(book) == 7
    assert len(loads) == 1


def test_it_is_loaded_again_only_when_the_rows_change(make, loads):
    book = make("SUBTOTAL(109,Hoja1!B2:B4)")
    assert result(book) == 7
    hide(book, 3)
    assert result(book) == 5
    book.set_cell(0, 2, 2, 10)
    assert result(book) == 14
    assert len(loads) == 2
    hide(book, 3, hidden=False)
    assert result(book) == 16
    assert len(loads) == 3


@pytest.mark.parametrize("saves", [False, True])
def test_a_row_hidden_before_the_first_calculation_counts(make, tmp_path, saves):
    book = make("SUBTOTAL(109,Hoja1!B2:B4)", saved="7")
    hide(book, 3)
    if saves:
        book.save_as(tmp_path / "otro.xlsx")
    assert result(book) == 5


def test_an_edit_and_a_hidden_row_arrive_together(make):
    book = make("SUBTOTAL(109,Hoja1!B2:B4)")
    # Depende de lo editado, no mira las filas y no se edita con ellas.
    book.set_cell(1, 8, 1, Formula("Hoja1!B2*5"))
    book.recalculate()
    book.set_cell(1, 5, 1, Formula("Hoja1!B2*3"))
    book.set_cell(1, 6, 1, Formula("NOEXISTE(1)"))
    book.set_cell(1, 7, 1, Formula("IFERROR(A6,8)"))
    book.set_cell(0, 2, 2, 10)
    hide(book, 3)
    assert book.recalculate() == {1: {(1, 1), (5, 1), (6, 1), (7, 1), (8, 1)}}
    values = [book.sheet(1).cell(row, 1).value for row in (1, 5, 6, 7, 8)]
    assert values == [14, 30, CellError("#NAME?"), 8, 50]


def test_two_changes_of_rows_before_a_calculation_are_both_noticed(make):
    book = make("SUBTOTAL(109,Hoja1!B2:B4)")
    book.set_cell(1, 2, 1, Formula("SUBTOTAL(109,Hoja1!B2:B3)"))
    book.recalculate()
    hide(book, 3)
    book.load_formulas()
    # Esta ya no cambia el segundo resultado, que aún no se ha puesto en la hoja.
    hide(book, 4)
    assert (result(book), result(book, 2)) == (1, 1)


def test_a_function_written_later_sees_the_rows_hidden_before(make):
    book = make("SUM(Hoja1!B2:B4)")
    book.recalculate()
    hide(book, 3)
    book.recalculate()
    book.set_cell(1, 2, 1, Formula("SUBTOTAL(109,Hoja1!B2:B4)"))
    assert result(book, 2) == 5


def test_a_function_written_in_a_filtered_book_follows_the_filter(make, loads):
    book = make("SUBTOTAL(9,Hoja1!B2:B4)")
    assert result(book) == 7
    book.filter_column(0, Area.parse("A1"), 1, ChosenValues(("a",)))
    assert result(book) == 5
    book.set_cell(1, 2, 1, Formula("SUBTOTAL(9,Hoja1!B2:B4)"))
    assert (result(book, 2), len(loads)) == (5, 2)


def test_a_function_inside_a_name_is_not_calculated(make):
    book = make("Total*2", saved="14", names=NAMES)
    hide(book, 3)
    assert result(book) == 14
    assert "TOTAL" in book.why_not_calculated(1, 1, 1)


def test_a_chart_sheet_does_not_load_it_again(make, loads):
    book = make("SUBTOTAL(109,Hoja1!B2:B4)", third="<sheetData/>")
    first, second, third = book.info.sheets
    sheets = (first, second, replace(third, has_cells=False))
    book._content.info = replace(book.info, sheets=sheets)
    assert book.sheet(2).rows == {}
    assert result(book) == 7
    assert (result(book), len(loads)) == (7, 1)


def test_what_excel_left_saved_stays_if_the_rows_do_not_change_it(make):
    # 99 no es lo que da la fórmula: así se ve si alguien la volvió a escribir.
    book = make("SUBTOTAL(9,Hoja1!B2:B4)", saved="99")
    book.recalculate()
    hide(book, 3)
    assert book.recalculate() == {}
    assert result(book) == 99


def test_hiding_every_row_leaves_nothing_to_add(make):
    book = make("SUBTOTAL(109,Hoja1!B2:B4)")
    assert result(book) == 7
    everything = Area(1, 1, MAX_ROW, MAX_COLUMN)
    change = book.resize_lines(0, everything, LineSize(hidden=True, of_rows=True))
    assert result(book) == 0
    book.put_back(0, change.before)
    assert result(book) == 7


@pytest.mark.parametrize("formula", ["SUBTOTAL(9,Montos)", "SUBTOTAL(9,Tabla1[monto])"])
def test_the_filter_counts_through_a_name_or_a_table(make, formula):
    names = NAMES.replace("Total", "Montos").replace("SUBTOTAL(109,", "").replace("4)", "4")
    book = make(formula, names=names, has_table=True)
    assert result(book) == 7
    book.filter_column(0, Area.parse("A1"), 1, ChosenValues(("a",)))
    assert result(book) == 5


def test_a_filter_that_cannot_be_read_does_not_stop_the_book(make):
    book = make("SUBTOTAL(9,Hoja1!B2:B4)", tail='<autoFilter ref="nada"/>')
    assert result(book) == 7


def test_what_depends_on_the_function_changes_too(make):
    book = make("SUBTOTAL(109,Hoja1!B2:B4)")
    book.set_cell(1, 2, 1, Formula("A1*2"))
    book.recalculate()
    hide(book, 3)
    assert book.recalculate() == {1: {(1, 1), (2, 1)}}
    assert result(book, 2) == 10
