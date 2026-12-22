"""Una fórmula que aquí no se calcula conserva su texto y su valor al editar y guardar."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from app.workbooks import EditError, open_workbook
from domain.formulas.inspection import Problem, Unsupported
from domain.sheets.cells import CellError, Formula
from domain.sheets.references import parse_cell
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook, write_new_workbook

FORMULAS = FIXTURES_DIR / "formulas.xlsx"
SHEET = "xl/worksheets/sheet1.xml"
# CUBEVALUE (dos), otro libro y un nombre que usa CUBEVALUE; y las que dependen de ellas.
KEPT = ("G1", "G2", "B5", "B8")
DEPENDENT = ("G3", "B7", "B9")
NO_NAME = CellError("#NAME?")


def put(book, reference, content):
    book.set_cell(0, *parse_cell(reference), content)


def cell(book, reference):
    return book.sheet(0).cell(*parse_cell(reference))


def values(book, *references):
    return [cell(book, reference).value for reference in references]


def xml_of(path, reference: str) -> bytes:
    """La celda tal como está en el archivo."""
    data = read_workbook(path).parts[SHEET].data
    return re.search(rb'<c r="%b".*?(?:/>|</c>)' % reference.encode(), data).group()


def saved(book, folder):
    book.recalculate()
    book.save_as(folder / "saved.xlsx")
    return open_workbook(folder / "saved.xlsx")


def with_formula(folder, old: str, new: str):
    """El fixture con otra fórmula en el archivo, escrita como la dejaría otro programa."""
    package = read_workbook(FORMULAS)
    part = package.parts[SHEET]
    assert part.data.count(old.encode()) == 1
    package.parts[SHEET] = replace(part, data=part.data.replace(old.encode(), new.encode()))
    write_new_workbook(package, folder / "source.xlsx")
    return folder / "source.xlsx"


def test_editing_and_saving_keeps_formula_and_value(tmp_path):
    book = open_workbook(FORMULAS)
    before = {name: cell(book, name) for name in KEPT + DEPENDENT}
    # A1 y A2 son argumentos de las dos CUBEVALUE.
    put(book, "A1", 40)
    put(book, "A2", 50)
    again = saved(book, tmp_path)
    assert values(again, "A1", "A2") == [40, 50]
    assert {name: cell(again, name) for name in before} == before
    for name in KEPT:
        assert xml_of(tmp_path / "saved.xlsx", name) == xml_of(FORMULAS, name)
    # Y siguen marcadas al volver a abrir.
    kept = again.load_formulas().kept[0]
    assert set(kept) == {parse_cell(name) for name in KEPT}
    assert kept[parse_cell("G1")] == Unsupported(Problem.FUNCTION, "CUBEVALUE")


def test_replacing_the_first_of_a_shared_group_keeps_the_rest(tmp_path):
    book = open_workbook(FORMULAS)
    put(book, "G1", 1)
    again = saved(book, tmp_path)
    assert cell(again, "G2").formula == Formula('CUBEVALUE("Datos",A2)')
    assert values(again, "G1", "G2") == [1, 6]
    assert parse_cell("G2") in again.load_formulas().kept[0]
    assert values(book, "G3") == [7]


def test_an_unsupported_array_keeps_all_its_values(tmp_path):
    source = with_formula(tmp_path, "A1:A3*10", 'CUBEVALUE("Datos",A1:A3)')
    book = open_workbook(source)
    put(book, "A1", 40)
    again = saved(book, tmp_path)
    assert values(again, "D1", "D2", "D3") == [10, 20, 30]
    assert xml_of(tmp_path / "saved.xlsx", "D1") == xml_of(source, "D1")


def test_a_new_one_shows_an_error_and_is_not_taken_as_empty(tmp_path):
    book = open_workbook(FORMULAS)
    put(book, "J1", Formula("NOEXISTE(A1)"))
    put(book, "J2", Formula("J1+1"))
    assert book.recalculate() == {0: {(1, 10), (2, 10)}}
    assert values(book, "J1", "J2") == [NO_NAME, NO_NAME]
    assert str(book.load_formulas().kept[0][1, 10]) == "función sin soporte NOEXISTE"
    again = saved(book, tmp_path)
    assert (cell(again, "J1").formula, cell(again, "J1").value) == (
        Formula("NOEXISTE(A1)"),
        NO_NAME,
    )
    # Al cambiarla por una que sí se calcula, deja de estar marcada.
    put(book, "J1", Formula("A1*3"))
    book.recalculate()
    assert values(book, "J1", "J2") == [3, 4]
    assert (1, 10) not in book.load_formulas().kept[0]


def test_a_new_reference_to_another_workbook_is_an_error_until_excel_reads_it():
    book = open_workbook(FORMULAS)
    put(book, "J1", Formula("[1]Hoja1!A1"))
    book.recalculate()
    assert values(book, "J1") == [CellError("#REF!")]


@pytest.mark.parametrize("text", ["SUM(A1:A3", "LEN()", "COUNTIF(1,1)", "[2]Hoja1!A1"])
def test_what_would_break_the_file_is_rejected_and_changes_nothing(text):
    book = open_workbook(FORMULAS)
    before = cell(book, "G1")
    with pytest.raises(EditError):
        put(book, "G1", Formula(text))
    assert cell(book, "G1") == before
    assert not book.has_changes


def test_a_badly_written_formula_that_came_in_the_file_is_kept(tmp_path):
    source = with_formula(tmp_path, "SUM(A1:A3)", "SUM(A1:A3")
    book = open_workbook(source)
    put(book, "A1", 40)
    again = saved(book, tmp_path)
    assert again.load_formulas().reasons()["fórmula mal escrita"] == 1
    assert xml_of(tmp_path / "saved.xlsx", "B1") == xml_of(source, "B1")
