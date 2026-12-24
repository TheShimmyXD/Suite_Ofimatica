"""Qué celdas usa una regla por su valor, y qué se compara al admitir."""

from __future__ import annotations

import pytest

from domain.sheets.cells import CellError
from domain.sheets.references import Area
from domain.validation.admitting import admits, shown_plain
from domain.validation.citing import cited_cells, cited_names
from domain.validation.rules import CheckKind, Validation

HERE = (Area(1, 1, 1, 1),)


@pytest.mark.parametrize(
    ("formula", "cells"),
    [
        ("A3>3", ["A3"]),
        ("Datos!$A$3+'Mi hoja'!B2", ["Datos!$A$3", "'Mi hoja'!B2"]),
        ("SUM(A3)", []),
        ("SUM(A3+1)", ["A3"]),
        ("SUM(A3:B4,C5)", []),
        ("COUNTIF(A1:A9,B2)=1", ["B2"]),
        ("SUMIF(A1,B2,C3)", ["B2"]),
        ("IF(A1=1,B2,C3)", ["A1"]),
        ("OFFSET(A1,B2,0)", ["B2"]),
        ('LEN("A1"&A2)', ["A2"]),
        ("LOG10(5)+A:A+3:4", []),
        ("Tabla[A1]&B1", ["B1"]),
        ("(A3)", ["A3"]),
    ],
)
def test_cells_used_by_their_value(formula, cells):
    assert cited_cells(formula) == cells


def test_names_are_told_from_cells_functions_texts_and_logicals():
    formula = 'IF(Tasa>A1,TRUE,INDIRECT("Otro"))+Hoja1!Zona'
    assert cited_names(formula) == ["Tasa", "Hoja1!Zona"]


def test_a_blank_cell_opens_the_rule_only_if_blanks_are_ignored():
    rule = Validation(CheckKind.WHOLE, HERE, "greaterThan", ("A3+10",), allows_blank=True)
    assert admits(rule, 1.0, [10.0], cites_blank=True)
    # Lo que no es un entero no entra ni así.
    assert not admits(rule, "x", [10.0], cites_blank=True)
    strict = Validation(CheckKind.WHOLE, HERE, "greaterThan", ("A3+10",))
    assert not admits(strict, 1.0, [10.0], cites_blank=True)
    assert not admits(strict, None, [10.0])


def test_a_rule_without_its_operands_admits_nothing():
    assert not admits(Validation(CheckKind.DECIMAL, HERE, "between"), 1.0, [0.0])
    assert not admits(Validation(CheckKind.CUSTOM, HERE), 1.0)


def test_a_value_is_measured_as_excel_writes_it():
    values = (7.5, True, None, "a ", CellError("#N/A"))
    assert [shown_plain(value) for value in values] == ["7,5", "VERDADERO", "", "a ", None]
