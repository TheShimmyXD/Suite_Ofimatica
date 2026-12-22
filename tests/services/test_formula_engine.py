"""El motor dice qué fórmulas no sabe calcular y devuelve valores como los del libro."""

from __future__ import annotations

import pytest

from domain.formulas.inspection import Problem, Unsupported
from paths import FIXTURES_DIR
from services.formulas.engine import FormulaEngine, FormulaEngineError, SupportCheck

# Las 36 funciones que usan los libros del autor (H3 del plan).
USED = [
    "SUM",
    "IF",
    "LEN",
    "COUNTIF",
    "IFERROR",
    "VLOOKUP",
    "ROW",
    "AND",
    "HLOOKUP",
    "SUMIF",
    "INT",
    "MAX",
    "SEARCH",
    "MINA",
    "MIN",
    "MAXA",
    "COUNTA",
    "DATE",
    "COUNTIFS",
    "OR",
    "ROUND",
    "DATEDIF",
    "TRIM",
    "ISNUMBER",
    "TEXT",
    "NOT",
    "COUNT",
    "CONCATENATE",
    "CLEAN",
    "MATCH",
    "INDEX",
    "WORKDAY",
    "YEAR",
    "SUBSTITUTE",
    "INDIRECT",
    "TODAY",
]


@pytest.mark.parametrize("function", USED)
def test_used_function_is_known(function):
    assert SupportCheck()(f"{function}(A1)") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("_xlfn.XLOOKUP(1,A:A,B:B)", None),
        # IFERROR taparía el error de la función que falta: el resultado no la delata.
        ("IFERROR(CUBEVALUE(1),5)", Unsupported(Problem.FUNCTION, "CUBEVALUE")),
        ("_xlfn.NOEXISTE(1)", Unsupported(Problem.FUNCTION, "NOEXISTE")),
        ("SUM(A1:A5", Unsupported(Problem.MALFORMED)),
        ("SUM(A1;A2)", Unsupported(Problem.MALFORMED)),
        ("[1]Hoja1!A1+1", Unsupported(Problem.OTHER_WORKBOOK)),
        ("Roto+1", Unsupported(Problem.NAME, "ROTO")),
        ("SUM(Bueno)", None),
    ],
)
def test_why_a_formula_is_not_supported(text, expected):
    assert SupportCheck(frozenset({"ROTO"}))(text) == expected


def test_engine_explains_a_file_it_cannot_load():
    with pytest.raises(FormulaEngineError, match="no pudo cargar"):
        FormulaEngine(b"PK\x03\x04 cortado")


def test_values_come_out_as_in_a_cell():
    engine = FormulaEngine((FIXTURES_DIR / "cells.xlsx").read_bytes())
    engine.calculate()
    assert engine.value("Hoja1", 4, 2) == 5.5
    assert engine.value("Hoja1", 4, 1) == 46023.0
    assert engine.value("Hoja1", 4, 3) is True
    assert engine.value("Hoja1", 2, 1) == " café "
    assert engine.value("Hoja1", 1, 2) is None


def test_name_with_an_unknown_function_is_broken():
    engine = FormulaEngine((FIXTURES_DIR / "formulas.xlsx").read_bytes())
    assert engine.broken_names == {"CUBO"}
