"""Las 20 funciones más usadas dan lo mismo que Excel, salvo lo que falta corregir."""

from __future__ import annotations

import math

from domain.sheets.cells import Value
from domain.sheets.references import parse_cell
from services.formulas.engine import FormulaEngine
from tests.fixtures.excel_functions import FORMULA_COLUMN, build_book, read_cases

# Diferencia relativa que se admite entre dos resultados con decimales.
TOLERANCE = 1e-12

# Lo que el motor da distinto. Al corregir una, se quita de aquí: la prueba lo exige.
ARRAYS = {
    "MINA({FALSE,5})",
    "MINA({TRUE,5})",
    'MINA({"x",5})',
    "{MINA(IF(B1:B8>30,B1:B8))}",
    '{MINA(IF(B1:B8>30,B1:B8,"no"))}',
    "{MINA(IF(B1:B8>30,B1:B8,TRUE))}",
    "MAXA({TRUE,-5})",
    "MAXA({FALSE,-5})",
    'MAXA({"x",-5})',
    "{MAXA(IF(B1:B8>30,-B1:B8))}",
    "{MAXA(IF(B1:B8>30,-B1:B8,TRUE))}",
}
ARGUMENTS = {
    "VLOOKUP(2,#REF!,2,0)",
    "VLOOKUP(A4,#REF!,2,0)",
    'VLOOKUP(2,D1:F6,"2",0)',
    'AND("x",TRUE)',
    'OR("x",TRUE)',
    'MAX("x",1)',
    'MINA("x",1)',
}
# Excel en español escribe VERDADERO, #N/D y coma decimal, y así lee los textos.
LANGUAGE = {
    'IF("TRUE",1,2)',
    "LEN(A3)",
    'COUNTIF(H3:J3,"#N/A")',
    'INT("7.2")',
    'A7&"-"&A3',
    '1/3&""',
    '0.00001&""',
}


def same(result: Value, expected: Value) -> bool:
    if isinstance(result, float) and isinstance(expected, float):
        return math.isclose(result, expected, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
    return type(result) is type(expected) and result == expected


def test_functions_match_excel_except_the_known_differences():
    engine = FormulaEngine(build_book())
    engine.calculate()
    _, cases = read_cases()
    _, column = parse_cell(f"{FORMULA_COLUMN}1")
    different = {
        formula
        for row, (formula, expected) in enumerate(cases, 1)
        if not same(engine.value("Hoja1", row, column), expected)
    }
    assert different == ARRAYS | ARGUMENTS | LANGUAGE
