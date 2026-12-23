"""Editar cambia solo la hoja y lo que depende de ella, en los fixtures y en los libros reales."""

from __future__ import annotations

import re
import shutil

import pytest
from openpyxl.formula.translate import Translator

from app.workbooks import EditError, OpenWorkbook, open_workbook
from domain.formulas.translate import translate
from domain.sheets.cells import Formula, FormulaKind
from domain.sheets.references import column_letters
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from tests.app.test_workbooks import BOOKS
from tests.openpyxl_compare import differences

CHAIN_PARTS = {"xl/calcChain.xml", "xl/_rels/workbook.xml.rels", "[Content_Types].xml"}


def changed_parts(before, after) -> set[str]:
    a, b = read_workbook(before).parts, read_workbook(after).parts
    return {name for name in a.keys() | b.keys() if a.get(name) != b.get(name)}


def outside_the_cells(path, part: str) -> tuple[bytes, ...]:
    """Lo que hay antes y después de las celdas, sin la medida de la hoja."""
    data = re.sub(rb"<dimension [^>]*>", b"", read_workbook(path).parts[part].data)
    return data[: data.index(b"<sheetData")], data[data.rindex(b"sheetData") :]


def edit_one_of_each(book: OpenWorkbook, index: int) -> int:
    """Cambia una celda de cada clase que tenga la hoja. Devuelve cuántas cambió."""
    contents = {
        "constant": "texto <nuevo> & más",
        "number": 12.5,
        "formula": 7,
        "shared": Formula("1+1"),
        "empty": True,
    }
    done = 0
    spots = [(r, c, cell) for r, row in book.sheet(index).rows.items() for c, cell in row.items()]
    for row, column, cell in spots:
        if cell.formula is None:
            kind = {str: "constant", float: "number"}.get(type(cell.value), "empty")
        elif cell.formula.kind is FormulaKind.SHARED:
            kind = "shared" if cell.formula.text else ""
        else:
            kind = "formula"
        if kind not in contents:
            continue
        try:
            book.set_cell(index, row, column, contents[kind])
        except EditError:
            continue
        contents.pop(kind)
        done += 1
        if not contents:
            break
    area = book.sheet(index).used_area()
    book.set_cell(index, area.bottom + 3 if area else 1, area.right + 2 if area else 1, "nueva")
    return done + 1


@pytest.mark.parametrize("source", BOOKS)
def test_edit_touches_only_its_sheet(source, tmp_path):
    target = tmp_path / "edited.xlsx"
    book = open_workbook(source)
    index = max(range(len(book.info.sheets)), key=lambda i: len(book.sheet(i).rows))
    assert edit_one_of_each(book, index) >= 2
    book.save_as(target)

    part = book.info.sheets[index].part
    changed = changed_parts(source, target)
    assert part in changed
    assert changed <= {part, "xl/workbook.xml"} | CHAIN_PARTS
    untouched = outside_the_cells(source, part) == outside_the_cells(target, part)
    assert untouched, "cambió algo de la hoja fuera de sus celdas"

    # Lo guardado se lee igual que lo que había en memoria, en todas las hojas.
    again = open_workbook(target)
    different = [i for i in range(len(book.info.sheets)) if again.sheet(i) != book.sheet(i)]
    assert not different, f"hojas distintas al volver a abrir: {different}"


def test_edited_fixture_matches_openpyxl(tmp_path):
    target = tmp_path / "edited.xlsx"
    book = open_workbook(FIXTURES_DIR / "cells.xlsx")
    edit_one_of_each(book, 0)
    book.save_as(target)
    assert differences(target, book) == []


def test_value_without_formulas_leaves_the_workbook_part_alone(tmp_path):
    source, target = FIXTURES_DIR / "comments.xlsx", tmp_path / "edited.xlsx"
    book = open_workbook(source)
    book.set_cell(0, 1, 1, 3)
    book.save_as(target)
    assert changed_parts(source, target) == {book.info.sheets[0].part}


def test_second_save_keeps_the_first_edit(tmp_path):
    book = open_workbook(FIXTURES_DIR / "cells.xlsx")
    book.set_cell(0, 20, 1, "uno")
    book.save_as(tmp_path / "one.xlsx")
    book.set_cell(0, 21, 1, "dos")
    book.save_as(tmp_path / "two.xlsx")
    sheet = open_workbook(tmp_path / "two.xlsx").sheet(0)
    assert (sheet.cell(20, 1).value, sheet.cell(21, 1).value) == ("uno", "dos")


@pytest.mark.parametrize("source", BOOKS)
def test_shared_formulas_translate_like_openpyxl(source):
    book = open_workbook(source)
    wrong = 0
    for index in range(len(book.info.sheets)):
        sheet = book.sheet(index)
        masters = {}
        for row, cells in sheet.rows.items():
            for column, cell in cells.items():
                formula = cell.formula
                if formula is None or formula.kind is not FormulaKind.SHARED:
                    continue
                if formula.text:
                    masters[formula.group] = (row, column, formula.text)
                    continue
                top, left, text = masters[formula.group]
                origin, spot = (f"{column_letters(c)}{r}" for r, c in ((top, left), (row, column)))
                theirs = Translator(f"={text}", origin).translate_formula(spot)
                wrong += f"={translate(text, row - top, column - left)}" != theirs
    assert wrong == 0, f"{wrong} fórmulas traducidas distinto"


def test_redoing_over_the_first_cell_of_a_shared_formula_keeps_the_others(tmp_path):
    book = open_workbook(shutil.copy(FIXTURES_DIR / "cells.xlsx", tmp_path / "libro.xlsx"))
    change = book.change_cells(0, {(2, 3): (5.0, None)})
    edited = book.current_package().parts
    book.put_back(0, change.before)
    assert not book.has_changes
    book.put_back(0, change.after)
    assert book.current_package().parts == edited
    assert book.sheet(0).cell(3, 3).formula == Formula("B3*2")
    book.put_back(0, change.before)
    assert not book.has_changes
