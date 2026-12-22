"""Las 20 funciones más usadas dan lo mismo que Excel, salvo lo que falta corregir."""

from __future__ import annotations

import math
from pathlib import Path

from app.workbooks import open_workbook
from domain.sheets.cells import Value
from domain.sheets.references import parse_cell
from tests.fixtures.excel_functions import FORMULA_COLUMN, build_book, read_cases

# Diferencia relativa que se admite entre dos resultados con decimales.
TOLERANCE = 1e-12

# Lo que el motor da distinto. Al corregir una, se quita de aquí: la prueba lo exige.
# En COUNTIF y SUMIF, las celdas de texto que parecen un número.
KNOWN = {
    'COUNTIF(L1:L6,"2.5")',
    "COUNTIF(L1:L6,L2)",
    'COUNTIF(L1:L6,"<>2.5")',
    'COUNTIF(L1:L6,"<>2,5")',
    'COUNTIF(A1:A8,"<=2.5")',
}


def same(result: Value, expected: Value) -> bool:
    if isinstance(result, float) and isinstance(expected, float):
        return math.isclose(result, expected, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
    return type(result) is type(expected) and result == expected


def test_functions_match_excel_except_the_known_differences(tmp_path: Path):
    path = tmp_path / "casos.xlsx"
    path.write_bytes(build_book())
    engine = open_workbook(path).load_formulas().engine
    _, cases = read_cases()
    _, column = parse_cell(f"{FORMULA_COLUMN}1")
    different = {
        formula
        for row, (formula, expected) in enumerate(cases, 1)
        if not same(engine.value("Hoja1", row, column), expected)
    }
    assert different == KNOWN
