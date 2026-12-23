"""Las funciones que usa el autor dan lo mismo que Excel, salvo lo que falta corregir."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from app.workbooks import open_workbook
from domain.sheets.cells import Formula, Value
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
    # MATCH exacto en un valor que sale de una cuenta: Excel solo busca en celdas y en matrices.
    "MATCH(12,U1228:U1357*1,0)",
    'MATCH("t3 ",V1228:V1357&"",0)',
    # Lo que hace el motor con estas tres; no son de las 36.
    "SUMPRODUCT(ROW(1:3))",
    "N(W1340:W1449)",
    "MODE(W1340:W1449*1)",
    # Varios valores buscados a la vez dentro de SUM: Excel suma solo el primero.
    "{SUM(VLOOKUP(W1340:W1449,D1:F6,1))}",
}
KNOWN_SAMPLES = {
    'TEXT(2958465.99,"b")',
    # Un límite con punto, y regiones que no están en domain/formats/names.py.
    'TEXT(1.2,"[<1.5]""a"";""b""")',
    'TEXT(2,"[<1.5]""a"";""b""")',
    'TEXT(45299,"[$-416]mmmm")',
    'TEXT(45299,"[$-40C]mmmm")',
    'TEXT(45299,"[$-407]dddd")',
    # Una matriz donde va un valor: Excel toma el primero.
    "WORKDAY(N4,{1,2})",
    # Varios valores buscados a la vez, como en KNOWN.
    "{SUM(VLOOKUP({12,35},S1:S6,1))}",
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


def test_a_written_formula_gives_the_same_as_one_from_the_file(tmp_path: Path):
    """Al escribirla, el motor derramaría un rango que al cargar el libro no derrama."""
    path = tmp_path / "casos.xlsx"
    path.write_bytes(build_book())
    book = open_workbook(path)
    book.recalculate(read_date())
    engine, (_, cases) = book.load_formulas().engine, read_cases()
    _, column = parse_cell(f"{FORMULA_COLUMN}1")
    written = {
        row: (text, expected)
        for row, (text, expected) in enumerate(cases, 1)
        if ":" in text and not text.startswith("{") and text not in KNOWN
    }
    for row, (text, _) in written.items():
        engine.edit("Hoja1", row, column, Formula(text))
    engine.calculate(read_date())
    different = {
        text
        for row, (text, expected) in written.items()
        if not same(engine.value("Hoja1", row, column), expected)
    }
    assert len(written) > 300
    assert different == set()
