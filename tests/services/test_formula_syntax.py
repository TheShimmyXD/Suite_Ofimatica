"""Lo que se rechaza al escribir es lo que impide a Excel abrir el libro."""

from __future__ import annotations

import json

import pytest

from domain.formulas.signatures import SIGNATURES
from paths import FIXTURES_DIR
from services.formulas.syntax import FormulaSyntaxError, check_syntax
from tests.fixtures.excel_functions import FUNCTIONS, SAMPLES, read_cases

# Cada fórmula con si Excel 2024 abrió un libro que la llevaba (juez.py, un libro por fórmula).
OPENS = json.loads((FIXTURES_DIR.parent / "excel_opens.json").read_text(encoding="utf-8"))["cases"]
# Excel las abre y aquí se rechazan: dan #NAME? o las lee de otro modo, nunca lo que se quiso.
STRICTER = {
    *("=1", "¿1", "SUM (A1)", "SUM  (A1)", "1**2", "Hoja 1!A1", "NOT A1", "A1 AND A2"),
    *("Nada Nada", "#GETTING_DATA", "(" * 200 + "1" + ")" * 200),
}
# Funciones nuevas: sin el prefijo _xlfn., en el archivo Excel no las reconoce ni las revisa.
NEWER = [
    "BITLSHIFT",
    "BITRSHIFT",
    "BYCOL",
    "CONCAT",
    "CONFIDENCE.T",
    "ENCODEURL",
    "F.TEST",
    "FORMULATEXT",
    "IFNA",
    "LOGNORM.INV",
    "MINIFS",
    "NORM.S.DIST",
    "NORM.S.INV",
    "STDEV.P",
    "T.DIST",
    "XLOOKUP",
    "XOR",
]


def rejection(text: str) -> str:
    try:
        check_syntax(text)
    except FormulaSyntaxError as exc:
        return str(exc)
    return ""


def test_nothing_that_breaks_the_file_is_accepted():
    accepted = [text for text, opens in OPENS if not opens and not rejection(text)]
    # Las de otro libro dependen de cuántos enlaza este: las revisa OpenWorkbook.set_cell.
    assert [text for text in accepted if not text.lstrip("'").startswith("[")] == []


def test_what_excel_opens_is_accepted():
    rejected = {text for text, opens in OPENS if opens and rejection(text)}
    assert {text for text in rejected if text.partition("(")[0] not in NEWER} == STRICTER


@pytest.mark.parametrize("source", [FUNCTIONS, SAMPLES])
def test_every_formula_that_excel_calculated_is_accepted(source):
    texts = [text.removeprefix("{") for text, _ in read_cases(source)[1]]
    assert [text for text in texts if rejection(text.removesuffix("}"))] == []


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("SUM(A1", "La fórmula está mal escrita."),
        ("LEN()", "Faltan argumentos en la función LEN."),
        ("_xlfn.IFNA(1,2,3)", "Sobran argumentos en la función IFNA."),
        ("COUNTIFS(A1,1,A2)", "Faltan o sobran argumentos en la función COUNTIFS."),
        ("COUNTIF(5,1)", "El argumento 1 de COUNTIF debe ser un rango."),
        ("SUM({A1,2})", "Entre llaves solo pueden ir números, textos y errores."),
    ],
)
def test_the_message_says_what_to_fix(text, message):
    assert rejection(text) == message


def test_signatures_cover_the_functions_of_the_author():
    assert SIGNATURES["IF"].counts == {2, 3}
    assert SIGNATURES["SUMIFS"].ranges >= {1, 2, 4}
    assert 254 in SIGNATURES["COUNTIFS"].counts and 253 not in SIGNATURES["COUNTIFS"].counts
