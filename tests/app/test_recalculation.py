"""Tras una edición cambia solo lo que depende de ella, y los ciclos quedan como en Excel."""

from __future__ import annotations

import pytest

from app.workbooks import open_workbook
from domain.formulas.inspection import formulas_in
from domain.sheets.cells import CellError, Formula
from domain.sheets.references import parse_cell
from paths import FIXTURES_DIR
from tests.app.test_workbooks import BOOKS

FORMULAS = FIXTURES_DIR / "formulas.xlsx"
# Columna libre del fixture, para no chocar con sus datos.
FREE = 10
CHAIN = 200


@pytest.fixture
def book():
    return open_workbook(FORMULAS)


def put(book, reference, content):
    book.set_cell(0, *parse_cell(reference), content)


def value(book, reference):
    return book.sheet(0).cell(*parse_cell(reference)).value


def test_a_chain_follows_its_first_cell(book):
    book.set_cell(0, 1, FREE, 1)
    for row in range(2, CHAIN + 1):
        book.set_cell(0, row, FREE, Formula(f"J{row - 1}+1"))
    book.recalculate()
    assert book.sheet(0).cell(CHAIN, FREE).value == CHAIN
    book.set_cell(0, 1, FREE, 11)
    assert book.recalculate() == {0: {(row, FREE) for row in range(2, CHAIN + 1)}}
    assert book.sheet(0).cell(CHAIN, FREE).value == CHAIN + 10
    # A mitad de la cadena, lo de arriba no se toca.
    half = CHAIN // 2
    book.set_cell(0, half, FREE, 0)
    assert book.recalculate() == {0: {(row, FREE) for row in range(half + 1, CHAIN + 1)}}


def test_only_what_depends_on_the_edit_changes(book):
    book.set_cell(1, 1, 1, 7)
    assert book.recalculate() == {0: {(2, 2)}}
    assert value(book, "B2") == 8


def test_names_tables_and_arrays_follow_the_edit(book):
    put(book, "A1", 4)
    put(book, "F2", 11)
    book.recalculate()
    results = {name: value(book, name) for name in ("B1", "B3", "B4", "C1", "D1", "D2")}
    assert results == {"B1": 9, "B3": 18, "B4": 31, "C1": 8, "D1": 40, "D2": 20}


def test_the_rest_of_an_array_is_updated(book):
    put(book, "A3", 5)
    assert (3, 4) in book.recalculate()[0]
    assert value(book, "D3") == 50


def test_edit_before_the_first_calculation_is_not_lost_by_saving(book, tmp_path):
    put(book, "A1", 4)
    book.save_as(tmp_path / "copy.xlsx")
    book.recalculate()
    assert value(book, "B1") == 9


def test_same_result_still_fills_the_edited_cell(book):
    put(book, "J1", 5)
    book.recalculate()
    put(book, "J1", Formula("2+3"))
    assert book.recalculate() == {0: {(1, FREE)}}
    assert value(book, "J1") == 5


def test_nothing_to_do_changes_nothing(book):
    assert book.recalculate() == {}


def test_deleted_cell_counts_as_empty(book):
    put(book, "A1", None)
    book.recalculate()
    assert value(book, "B1") == 5


def test_error_reaches_its_dependents(book):
    put(book, "A1", CellError("#N/A"))
    book.recalculate()
    assert value(book, "B1") == CellError("#N/A")


def test_text_that_looks_like_a_number_or_a_formula_stays_text(book):
    put(book, "J1", "5")
    put(book, "J2", "=1+1")
    put(book, "J3", Formula("ISTEXT(J1)"))
    put(book, "J4", Formula("ISTEXT(J2)"))
    book.recalculate()
    assert (value(book, "J3"), value(book, "J4")) == (True, True)


def test_edited_formula_without_support_is_listed_and_can_be_replaced(book):
    put(book, "J1", Formula("CUBEVALUE(1)"))
    book.recalculate()
    calculation = book.load_formulas()
    assert (1, FREE) in calculation.kept[0]
    put(book, "J1", Formula("A1+1"))
    book.recalculate()
    assert (1, FREE) not in calculation.kept[0]
    assert value(book, "J1") == 2


def test_new_cycle_is_zero_and_marked(book):
    # Medido en Excel 2024 el 2026-12-22: la fórmula que cierra el ciclo da 0, sin error.
    put(book, "J1", Formula("J1+1"))
    book.recalculate()
    assert value(book, "J1") == 0
    assert book.load_formulas().circular == {(0, (1, FREE))}


@pytest.mark.parametrize("text", ["J1+1", "SUM(J1:J3)", "Hoja1!J1+1"])
def test_formula_that_reads_itself_is_a_cycle_over_a_cell_with_something(book, text):
    # El motor la rechazaba si la celda ya tenía algo, también al rehacer.
    put(book, "J1", 5)
    book.recalculate()
    change = book.change_cells(0, {(1, FREE): (Formula(text), None)})
    book.recalculate()
    assert book.load_formulas().circular == {(0, (1, FREE))}
    book.put_back(0, change.before)
    book.recalculate()
    assert (value(book, "J1"), book.load_formulas().circular) == (5, set())
    book.put_back(0, change.after)
    book.recalculate()
    assert book.load_formulas().circular == {(0, (1, FREE))}


def test_chain_that_becomes_a_cycle_keeps_its_values_until_it_is_broken(book):
    # Mismos pasos y resultados que en Excel 2024, 2026-12-22.
    put(book, "J1", 5)
    put(book, "J2", Formula("J1*2"))
    put(book, "J3", Formula("J2+1"))
    book.recalculate()
    put(book, "J1", Formula("J3"))
    book.recalculate()
    assert [value(book, name) for name in ("J1", "J2", "J3")] == [0, 10, 11]
    assert book.load_formulas().circular == {(0, (row, FREE)) for row in (1, 2, 3)}
    put(book, "J1", 6)
    book.recalculate()
    assert [value(book, name) for name in ("J1", "J2", "J3")] == [6, 12, 13]
    assert book.load_formulas().circular == set()


def test_cycle_in_an_unused_branch_is_not_a_cycle(book):
    put(book, "J1", True)
    put(book, "J2", Formula("IF(J1,1,J3)"))
    put(book, "J3", Formula("J2+1"))
    book.recalculate()
    assert (value(book, "J2"), value(book, "J3")) == (1, 2)
    assert book.load_formulas().circular == set()
    put(book, "J1", False)
    book.recalculate()
    assert (value(book, "J2"), value(book, "J3")) == (1, 2)
    assert book.load_formulas().circular == {(0, (2, FREE)), (0, (3, FREE))}


def test_cycle_saved_in_the_book_is_marked_on_loading(book, tmp_path):
    put(book, "J1", Formula("J1+1"))
    book.recalculate()
    book.save_as(tmp_path / "cycle.xlsx")
    again = open_workbook(tmp_path / "cycle.xlsx")
    assert again.load_formulas().circular == {(0, (1, FREE))}
    assert value(again, "J1") == 0


@pytest.mark.parametrize("source", BOOKS)
def test_unrelated_edit_leaves_every_result_alone(source):
    book = open_workbook(source)
    index = next(i for i, info in enumerate(book.info.sheets) if info.has_cells)
    sheets = [book.sheet(i) for i in range(len(book.info.sheets))]
    before = [
        {spot: sheet.cell(*spot).value for spot, _, _ in formulas_in(sheet)} for sheet in sheets
    ]
    area = sheets[index].used_area()
    book.set_cell(index, (area.bottom if area else 0) + 50, 1, 1)
    # Con la fecha en que se guardó: si no, TODAY cambia con razón.
    book.recalculate(book.info.saved_at)
    after = [
        {spot: sheet.cell(*spot).value for spot, _, _ in formulas_in(sheet)} for sheet in sheets
    ]
    # Sin el contenido del libro en el mensaje si falla. Las que venían sin resultado reciben uno.
    pairs = zip(after, before, strict=True)
    wrong = sum(a[spot] != b[spot] for a, b in pairs for spot in b if b[spot] is not None)
    assert wrong == 0


def test_edited_formula_follows_the_rules_of_excel_and_keeps_its_text(book, tmp_path):
    put(book, "J1", 2.5)
    put(book, "J2", Formula('J1&"-"&(J1>2)'))
    put(book, "J3", Formula('MAX("2,5",MINA({TRUE,7}))'))
    book.recalculate()
    assert (value(book, "J2"), value(book, "J3")) == ("2,5-VERDADERO", 7)
    book.save_as(tmp_path / "reglas.xlsx")
    saved = open_workbook(tmp_path / "reglas.xlsx").sheet(0).cell(*parse_cell("J2"))
    assert saved.formula == Formula('J1&"-"&(J1>2)')
