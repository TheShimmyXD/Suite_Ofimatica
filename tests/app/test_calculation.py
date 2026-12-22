"""Todas las fórmulas llegan al motor o quedan listadas con su motivo."""

from __future__ import annotations

from collections import Counter

import pytest

from app.workbooks import open_workbook
from domain.formulas.inspection import formulas_in
from domain.sheets.cells import Formula
from paths import FIXTURES_DIR
from tests.app.test_workbooks import BOOKS

FORMULAS = FIXTURES_DIR / "formulas.xlsx"


@pytest.mark.parametrize("source", BOOKS)
def test_every_formula_is_loaded_or_listed(source):
    book = open_workbook(source)
    calculation = book.load_formulas()
    total = sum(
        len(list(formulas_in(book.sheet(index))))
        for index, info in enumerate(book.info.sheets)
        if info.has_cells
    )
    assert calculation.loaded + calculation.reasons().total() == total
    if source.parent != FIXTURES_DIR:
        assert calculation.reasons() == Counter()


def test_references_resolve_and_the_rest_keeps_its_last_value():
    book = open_workbook(FORMULAS)
    calculation = book.load_formulas()
    assert calculation.reasons() == {
        "función sin soporte CUBEVALUE": 2,
        "referencia a otro libro": 1,
        "nombre que no se puede calcular CUBO": 1,
    }
    calculation.engine.calculate()
    sheet = book.sheet(0)
    wrong = [
        (row, column)
        for row, cells in sheet.rows.items()
        for column, cell in cells.items()
        if calculation.engine.value("Hoja1", row, column) != cell.value
    ]
    assert wrong == []


def test_loading_formulas_does_not_change_what_is_saved(tmp_path):
    book = open_workbook(FORMULAS)
    book.load_formulas()
    assert not book.has_changes
    book.save_as(tmp_path / "copy.xlsx")
    formula = open_workbook(tmp_path / "copy.xlsx").sheet(0).cell(5, 2).formula
    assert formula == Formula("[1]Hoja1!$A$1*2")


def test_edits_reach_the_engine():
    book = open_workbook(FORMULAS)
    book.set_cell(0, 1, 1, 11)
    book.set_cell(0, 10, 2, Formula("SUM(A1:A3)*2"))
    calculation = book.load_formulas()
    calculation.engine.calculate()
    assert calculation.engine.value("Hoja1", 1, 2) == 16
    assert calculation.engine.value("Hoja1", 10, 2) == 32


def test_badly_written_formula_is_listed():
    book = open_workbook(FORMULAS)
    book.set_cell(0, 10, 2, Formula("SUM(A1:A3"))
    assert book.load_formulas().reasons()["fórmula mal escrita"] == 1
