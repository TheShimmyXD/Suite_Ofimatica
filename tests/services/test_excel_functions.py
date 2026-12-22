"""Las funciones que usa el autor dan lo mismo que Excel, salvo lo que falta corregir."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from app.workbooks import open_workbook
from domain.sheets.cells import Value
from domain.sheets.references import parse_cell
from tests.fixtures.excel_functions import (
    FORMULA_COLUMN,
    FUNCTIONS,
    SAMPLES,
    build_book,
    read_cases,
    read_date,
)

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
    # CHAR no es de las 36: el motor no da el carácter 129.
    'LEN(CLEAN("a"&CHAR(129)&"b"))',
    # Un nombre que no existe: el motor da #NAME? si INDIRECT va dentro de otra función.
    'SUM(INDIRECT("B1.B3"))',
    # Varias direcciones a la vez.
    'SUM(INDIRECT({"B1","B2"}))',
    '{SUM(SUM(INDIRECT({"B1","B2"})))}',
    '{SUM(SUMIF(INDIRECT({"B1:B2","B3:B4"}),">0"))}',
    # Un rango donde va un valor, como en KNOWN_SAMPLES.
    'SUM(INDIRECT("B1:B3")*2)',
}
KNOWN_SAMPLES = {
    # Excel se queda con una fracción más corta que la mejor de tres cifras.
    'TEXT(1234.567,"# ???/???")',
    'TEXT(-1234.567,"# ???/???")',
    'TEXT(2958465.99,"b")',
    # Un límite con punto, y regiones que no están en domain/formats/names.py.
    'TEXT(1.2,"[<1.5]""a"";""b""")',
    'TEXT(2,"[<1.5]""a"";""b""")',
    'TEXT(45299,"[$-416]mmmm")',
    'TEXT(45299,"[$-40C]mmmm")',
    'TEXT(45299,"[$-407]dddd")',
    # Un rango donde va un valor: Excel toma el de su fila y el motor lo derrama.
    'MATCH("m",Q1:Q5&"",1)',
    "TRIM(Q1:Q2)",
    "YEAR(N4:N5)",
    "CONCATENATE(Q1:Q2)",
    "CLEAN(Q1:Q2)",
    'SUBSTITUTE(Q1:Q2,"a","")',
    'TEXT(O1:O2,"0")',
    'DATEDIF(N4:N5,N5,"d")',
    "WORKDAY(N4,{1,2})",
    # La búsqueda aproximada con números y textos mezclados: en MATCH ya está.
    "VLOOKUP(30,S1:S6,1)",
}
# Una fecha junto a General, en la misma sección.
DATE_WITH_GENERAL = '"dd General")'


def same(result: Value, expected: Value) -> bool:
    if isinstance(result, float) and isinstance(expected, float):
        return math.isclose(result, expected, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
    return type(result) is type(expected) and result == expected


def differences(source: Path, folder: Path) -> set[str]:
    path = folder / "casos.xlsx"
    path.write_bytes(build_book(source))
    book = open_workbook(path)
    book.recalculate(read_date(source))
    engine = book.load_formulas().engine
    _, cases = read_cases(source)
    _, column = parse_cell(f"{FORMULA_COLUMN}1")
    return {
        formula
        for row, (formula, expected) in enumerate(cases, 1)
        if not same(engine.value("Hoja1", row, column), expected)
    }


@pytest.mark.parametrize(
    ("source", "known"), [(FUNCTIONS, KNOWN), (SAMPLES, KNOWN_SAMPLES)], ids=["casos", "muestras"]
)
def test_functions_match_excel_except_the_known_differences(source, known, tmp_path: Path):
    different = differences(source, tmp_path)
    assert {text for text in different if not text.endswith(DATE_WITH_GENERAL)} == known
