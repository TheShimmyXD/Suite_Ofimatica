"""Lo que se teclea en una celda se guarda como en Excel, y la barra muestra lo mismo que él."""

from __future__ import annotations

import json
from datetime import date

import pytest

from domain.formats.file_code import LOCAL_FORMATS
from domain.sheets.cells import CellError, Formula
from domain.sheets.editing import EditError
from domain.sheets.entry import Entry, entry_text, formula_text, read_entry
from domain.sheets.styles import CellStyle
from paths import FIXTURES_DIR
from services.ooxml.styles_reader import BUILTIN_FORMATS

BANK = json.loads((FIXTURES_DIR.parent / "excel_typing.json").read_text(encoding="utf-8"))
BREAKS = json.loads((FIXTURES_DIR.parent / "excel_breaks.json").read_text(encoding="utf-8"))
# El día en que Excel leyó 5/3 sin año.
TODAY = date.fromisoformat(BANK["date"])
GENERAL = CellStyle()
# Los formatos del banco van como los escribe el Excel en español.
FORMATS = {
    "General": 0,
    "0%": 9,
    "0,00%": 10,
    "d/mm/yyyy": 14,
    "h:mm": 20,
    "0,00E+00": 11,
    "# ?/?": 12,
    "0,00": 2,
    "#.##0": 3,
    "@": 49,
}
# En qué difiere la suite, a propósito o sin importancia.
KNOWN = {
    # Excel pone el formato científico aunque el número no quepa y quede el texto.
    "1E400",
    # Cifras de otro alfabeto.
    "٣",
    # Excel solo la entiende con un espacio que no se parte.
    "10:30 p. m.",
}


def style_of(form: str) -> CellStyle:
    if form in FORMATS:
        number = FORMATS[form]
        return CellStyle(number_format_id=number, number_format=BUILTIN_FORMATS.get(number, ""))
    swapped = form.translate(str.maketrans(",.", ".,"))
    return CellStyle(number_format_id=170, number_format=swapped, number_format_is_builtin=False)


def stored(entry: Entry) -> object:
    content = entry.content
    if isinstance(content, Formula):
        return {"formula": content.text}
    if isinstance(content, CellError):
        return {"error": content.code}
    return pytest.approx(content, rel=1e-15) if isinstance(content, float) else content


def test_with_a_line_break_everything_but_a_formula_is_text():
    for case in BREAKS["keyed"]:
        text, seen = case["texts"][0].removeprefix("edit:"), case["seen"][0]
        # Con formato de porcentaje Excel mete el signo mientras se teclea.
        if "\n" not in text or case.get("form") == "0%":
            continue
        content = read_entry(text, style_of(case.get("form", "General")), TODAY).content
        assert isinstance(content, Formula) == seen[3], text
        if not isinstance(content, Formula):
            assert content == seen[0]
            assert entry_text(content, GENERAL) == ("'" + content if content[0] == "=" else content)


def test_typed_values_are_stored_as_in_excel():
    wrong = []
    for form, text, value, number, code, _ in BANK["typed"]:
        style = style_of(form)
        # Por COM un 5 en una celda de porcentaje es 500 %; con el teclado, 5 % (la otra prueba).
        if text in KNOWN or form.endswith("%"):
            continue
        entry = read_entry(text, style, TODAY)
        after = style.number_format_id if entry.number_format is None else entry.number_format
        expected = number if code is None or number in LOCAL_FORMATS else style.number_format_id
        if stored(entry) != value and not (value == "" and entry.content == ""):
            wrong.append((form, text, value, entry))
        elif after != expected:
            wrong.append((form, text, expected, after))
    assert wrong == []


def test_keys_are_read_as_in_excel():
    wrong = []
    for form, text, is_formula, content, _ in BANK["keyed"]:
        entry = read_entry(text, style_of(form), TODAY)
        got = entry.content
        if is_formula:
            # sum está en inglés: Excel en español no la conoce y la suite sí (D-16).
            same = isinstance(got, Formula) and f"={got.text}".lower() == content.lower()
        else:
            same = got == (content if isinstance(got, str) else float(content))
        if not same:
            wrong.append((form, text, content, got))
    assert wrong == []


def test_bar_shows_what_excel_shows():
    cases = [*BANK["bar"], *(case for case in BANK["shown"] if not isinstance(case[0], str))]
    wrong = []
    for value, form, shown in cases:
        value = value if isinstance(value, bool) else float(value)
        got = entry_text(value, style_of(form))
        if got.replace("\xa0", " ") != shown.replace("\xa0", " "):
            wrong.append((value, form, shown, got))
    # Con 21 cifras o más Excel aún las escribe todas; aquí pasa a exponente en 1e20.
    assert [case for case in wrong if abs(case[0]) != 1e20] == []


def test_what_the_bar_shows_is_read_back():
    for value, form, _ in BANK["bar"]:
        style = style_of(form)
        if form == "@":
            continue
        again = read_entry(entry_text(float(value), style), style, TODAY).content
        # La barra muestra segundos enteros y 15 cifras.
        assert again == pytest.approx(value, abs=1e-5), (value, form)


@pytest.mark.parametrize("text", ["5", "10%", "=A1", "+A1", "'a", "VERDADERO", "1/2/2026", "#N/D"])
def test_a_text_that_looks_like_something_else_keeps_being_text(text):
    shown = entry_text(text, GENERAL)
    assert shown == f"'{text}"
    assert read_entry(shown, GENERAL, TODAY).content == text


def test_dates_of_a_1904_book_count_from_1904():
    entry = read_entry("5/3/2026", GENERAL, TODAY, uses_1904=True)
    assert entry == Entry(46086.0 - 1462, 14)
    style = CellStyle(number_format_id=14)
    assert entry_text(entry.content, style, uses_1904=True) == "5/03/2026"


def test_unreadable_formula_says_why():
    with pytest.raises(EditError, match="Separa los argumentos con ;"):
        read_entry("=SUMA(A1,B1)", GENERAL, TODAY)
    assert formula_text("SUM(A1,2.5)") == "=SUM(A1;2,5)"
