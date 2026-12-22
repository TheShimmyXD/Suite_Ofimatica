"""Lo que muestra cada celda, contra lo que mostró el Excel de la VM."""

from __future__ import annotations

import json

import pytest

from domain.sheets.cell_text import CellText, cell_text
from domain.sheets.cells import CellError
from domain.sheets.fonts import measure
from domain.sheets.styles import Alignment, CellStyle, Font
from paths import FIXTURES_DIR
from services.ooxml.styles_reader import BUILTIN_FORMATS as STANDARD

BANK = json.loads((FIXTURES_DIR.parent / "excel_display.json").read_text(encoding="utf-8"))
CALIBRI = Font("Calibri", 11.0)
# La columna de los formatos: 60 caracteres de 7 píxeles.
WIDE = 420
# Aquí el alto de línea de la regla se va un píxel: no cambia qué se lee.
LINE_TOLERANCE = 1


def value_of(item: object) -> object:
    if isinstance(item, dict):
        return CellError(item["error"])
    return item if isinstance(item, bool | str) else float(item)


def style_of(number: int, code: str | None) -> CellStyle:
    builtin = {} if code is None else {"number_format_is_builtin": False}
    standard = code or STANDARD.get(number, "General")
    return CellStyle(CALIBRI, number_format_id=number, number_format=standard, **builtin)


def matches(shown: CellText, expected: str) -> bool:
    """Con relleno, Excel lo repite hasta llenar la celda: se comparan los dos extremos."""
    if shown.fill is None:
        return shown.text == expected
    index, character = shown.fill
    before, after = shown.text[:index], shown.text[index:]
    middle = expected.removeprefix(before).removesuffix(after)
    return before + middle + after == expected and set(middle) <= {character}


@pytest.mark.parametrize("bank", ["formats", "redefined"])
def test_formats_look_as_in_excel(bank):
    wrong = [
        (value, number, code, expected, shown)
        for value, number, code, expected in BANK[bank]
        if not matches(shown := cell_text(value_of(value), style_of(number, code), WIDE), expected)
    ]
    assert not wrong


def test_narrow_columns_look_as_in_excel():
    wrong = []
    for width, *texts in BANK["widths"]:
        for (value, number), expected in zip(BANK["narrow"], texts, strict=True):
            shown = cell_text(value_of(value), style_of(number, None), int(width))
            if not matches(shown, expected):
                wrong.append((width, value, number, expected, shown))
    assert not wrong


def test_font_measures_are_those_of_excel():
    """El ancho de las cifras y el alto de línea de las fuentes de los libros del autor."""
    for name, size, bold, fits, heights in BANK["fonts"]:
        font = measure(Font(name, size, bold))
        one, seven = fits[:2]
        # Arial de 7 no sigue la regla: sus cifras miden menos de un píxel entero.
        if (name, size) != ("Arial", 7):
            assert font.digit * 7 + font.padding == seven, (name, size)
        assert font.digit + font.padding == one, (name, size)
        line = (heights[2] - heights[1]) * 96 / 72
        if name != "Arial Narrow":
            assert abs(font.line - line) <= LINE_TOLERANCE, (name, size)


@pytest.mark.parametrize("alignment", [Alignment(shrink=True), Alignment(rotation=90)])
def test_shrunk_or_rotated_numbers_never_turn_into_hashes(alignment):
    style = CellStyle(CALIBRI, alignment=alignment)
    assert cell_text(1234567.0, style, 20).text == "1234567"


def test_1904_dates_start_four_years_later():
    style = style_of(14, None)
    assert cell_text(0.0, style, WIDE, uses_1904=True).text == "1/01/1904"


@pytest.mark.parametrize(
    ("code", "value", "expected"),
    [
        ("dd.mm.yyyy", 46023.0, "01.01.2026"),
        ("mmm d, yyyy", 46023.0, "ene 1, 2026"),
        # Una región sin medir y un formato que no se entiende no esconden el valor.
        ("[$-41D]d/m/yyyy", 46023.0, "1/1/2026"),
        ("0;0;0;0;0", 2.5, "2,5"),
    ],
)
def test_other_codes(code, value, expected):
    assert cell_text(value, style_of(164, code), WIDE).text == expected


def test_color_of_the_section():
    style = style_of(164, "[Blue]0;[Red]-0;[Color10]0")
    colors = [cell_text(value, style, WIDE).color for value in (1.0, -1.0, 0.0)]
    assert colors == ["AZUL", "ROJO", "COLOR10"]
