"""Qué funciones, nombres y libros usa una fórmula, sin confundirlos con textos ni hojas."""

from __future__ import annotations

import pytest

from domain.formulas.inspection import (
    Problem,
    Unsupported,
    find_unsupported,
    formulas_in,
    functions_in,
    linked_books_in,
    names_in,
    shown_name,
    uses_other_workbook,
)
from domain.sheets.cells import Cell, Formula, FormulaKind, Sheet
from domain.sheets.references import Area


@pytest.mark.parametrize(
    ("text", "functions"),
    [
        ("SUM(A1:A3)+max(1,2)", {"SUM", "MAX"}),
        ('IF(A1="SUM(1)",_xlfn.XLOOKUP(1,A:A,B:B),0)', {"IF", "_XLFN.XLOOKUP"}),
        ("'Hoja LEN(1)'!A1*(2+3)", set()),
        ("STDEV.S(Ventas[Valor (USD)])", {"STDEV.S"}),
        ("A1*(B1)", set()),
    ],
)
def test_functions(text, functions):
    assert functions_in(text) == functions


def test_names_leave_out_functions_sheets_texts_and_columns():
    text = "SUM(Rango)*Tasa+Hoja2!A1&\"Texto\"&Ventas[Valor]&'Otra hoja'!B2"
    assert names_in(text) == {"RANGO", "TASA", "A1", "VENTAS", "B2"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[1]Hoja1!$A$1", True),
        ("SUM('[2]Hoja uno'!A1:A3)", True),
        ("[1]!Nombre", True),
        ("Ventas[1]*Hoja1!A1", False),
        ("Ventas[[#This Row],[1]]", False),
        ('"[1]Hoja1!A1"&B1', False),
    ],
)
def test_other_workbook(text, expected):
    assert uses_other_workbook(text) is expected


def test_newer_function_is_shown_without_its_prefix():
    assert shown_name("_XLFN._XLWS.FILTER") == "FILTER"


def test_shared_cells_get_the_text_of_their_group():
    area = Area(1, 1, 2, 1)
    first = Cell(1.0, Formula("B1*2", FormulaKind.SHARED, area, 0))
    second = Cell(2.0, Formula("", FormulaKind.SHARED, group=0))
    sheet = Sheet(rows={1: {1: first}, 2: {1: second, 2: Cell(5.0)}})
    assert [(spot, text) for spot, _, text in formulas_in(sheet)] == [
        ((1, 1), "B1*2"),
        ((2, 1), "B1*2"),
    ]


def test_data_table_is_never_calculated():
    formula = Formula("", FormulaKind.DATA_TABLE, Area(1, 1, 2, 2))
    sheet = Sheet(rows={1: {1: Cell(1.0, formula)}})
    assert find_unsupported(sheet, lambda text: None) == {(1, 1): Unsupported(Problem.DATA_TABLE)}


def test_linked_books():
    text = "[1]Hoja1!A1+'[12]Otra hoja'!B2+Ventas[3]+LEN(\"[4]Hoja1!A1\")"
    assert linked_books_in(text) == {1, 12}
