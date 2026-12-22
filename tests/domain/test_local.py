"""Fórmulas escritas en español o en inglés, contra lo que guardó Excel."""

from __future__ import annotations

import json

import pytest

from domain.formulas.function_names import SPANISH_NAMES, english_name, file_name, screen_name
from domain.formulas.local import LocalFormulaError, to_file, to_screen
from domain.formulas.signatures import SIGNATURES
from paths import FIXTURES_DIR
from services.formulas.syntax import FormulaSyntaxError, check_syntax

BANK = json.loads((FIXTURES_DIR.parent / "excel_typing.json").read_text(encoding="utf-8"))
FORMULAS = {
    text: file for text, file, _ in BANK["formulas"] if text.startswith("=") and text != "="
}
# Lo que Excel en español no entiende, o guarda de otro modo, y la suite resuelve (D-16).
DIFFERENT = {
    "=SUM(A1:A3)": "SUM(A1:A3)",
    "=ROUND(A1;2)": "ROUND(A1,2)",
    "=IFNA(A1;0)": "_xlfn.IFNA(A1,0)",
    "=BUSCARV(A1;B1:C9;2;FALSE)": "VLOOKUP(A1,B1:C9,2,FALSE)",
    "=TRUE": "TRUE",
    "=#N/A": "#N/A",
    "=#REF!": "#REF!",
    "=SUMA(Tabla1[[#All],[Costo]])": "SUM(Tabla1[[#All],[Costo]])",
    "=SUMA (A1)": "SUM(A1)",
    "=SUMA(A1 ; B1)": "SUM(A1 , B1)",
    # Mismo número, sin pasarlo a entero.
    "=1,5E+3": "1.5E+3",
    "=1,5e3": "1.5e3",
    "=1E-3": "1E-3",
    # Excel corrige las mayúsculas de hojas y nombres; para calcular dan igual.
    "=hoja2!a1": "hoja2!A1",
    "=tasa*2": "tasa*2",
    # Excel ofrece cerrar estos paréntesis con una pregunta.
    "=(A1": "(A1)",
    "=SUMA((A1;B1)": "SUM((A1,B1))",
    # El analizador no admite una coma en el nombre de una columna.
    "=SUMA(Tabla1[Otro, dato])": None,
}


def saved(text: str) -> str | None:
    try:
        found = to_file(text)
        check_syntax(found)
    except (LocalFormulaError, FormulaSyntaxError):
        return None
    return found


def test_formulas_are_stored_as_in_excel():
    got = {text: saved(text[1:]) for text in FORMULAS}
    assert got == FORMULAS | DIFFERENT


def test_shown_formula_is_read_back_the_same():
    stored = [file for file in {**FORMULAS, **DIFFERENT}.values() if file and "_xludf" not in file]
    stored.remove("SUMA (A1)") if "SUMA (A1)" in stored else None
    assert [text for text in stored if to_file(to_screen(text)) != text] == []


def test_every_function_has_its_names():
    measured = {name: tuple(names) for name, names in BANK["functions"].items()}
    assert {name: (SPANISH_NAMES[name], file_name(name)) for name in measured} == measured
    assert set(SIGNATURES) - set(SPANISH_NAMES) == {"LET", "SINGLE"}


def test_a_name_never_becomes_another_function():
    # DECIMAL en español es FIXED: la DECIMAL inglesa se muestra con su nombre en español.
    assert (english_name("DECIMAL"), screen_name("DECIMAL")) == ("FIXED", "CONV.DECIMAL")
    assert [name for name in SPANISH_NAMES if english_name(screen_name(name)) != name] == []


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ('IF(A1>1.5,"a,b",{1,2;3,4})', 'IF(A1>1,5;"a,b";{1\\2;3\\4})'),
        ("_xlfn.XLOOKUP(A1,B:B,C:C)", "XLOOKUP(A1;B:B;C:C)"),
        ("Tabla1[[#This Row],[Costo]]*2", "Tabla1[@Costo]*2"),
        ("Tabla1[[#This Row],[Costo total]]", "Tabla1[@[Costo total]]"),
        ("SUM('Mi, hoja'!A1:B2,#REF!)", "SUM('Mi, hoja'!A1:B2;#¡REF!)"),
    ],
)
def test_screen_form(text, shown):
    assert to_screen(text) == shown
    assert to_file(shown) == text


@pytest.mark.parametrize("text", ["1.500*2", "A1*1.5", "SUM(A1,2)", "LET(x;1;x)", "@A1"])
def test_ambiguous_or_unmeasured_is_rejected(text):
    with pytest.raises(LocalFormulaError):
        to_file(text)
