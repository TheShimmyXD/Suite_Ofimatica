"""
Qué texto muestra una celda: su valor con su formato, en el ancho de su columna.

Las reglas salieron del Excel 2024 del autor (tests/fixtures/excel_display.json).
"""

from __future__ import annotations

from dataclasses import dataclass

from domain.formats.file_code import LOCAL_FORMATS, to_local
from domain.formats.format_code import FILL, FormatCode, FormatError, Section, parse_format
from domain.formats.formatting import write_value
from domain.formats.numbers import fit_general
from domain.formulas.spanish import ERROR_TEXTS, FALSE, TRUE
from domain.sheets.cells import CellError, Value
from domain.sheets.fonts import FontMeasure, measure
from domain.sheets.styles import CellStyle

_GENERAL = "General"
_HASH = "#"
# Del 1 de enero de 1900 al de 1904, contando el 29 de febrero de 1900 que Excel inventa.
DAYS_TO_1904 = 1462


@dataclass(frozen=True, slots=True)
class CellText:
    """
    text es lo que se ve. fill es en qué posición del texto va el relleno del formato y con qué
    carácter: lo de antes queda a la izquierda de la celda y lo de después, a la derecha.
    """

    text: str
    # Color que pide el formato, como lo nombra él: ROJO o COLOR 10.
    color: str | None = None
    fill: tuple[int, str] | None = None


def cell_text(value: Value, style: CellStyle, width: int, uses_1904: bool = False) -> CellText:
    """width es el ancho de la celda en píxeles. Un texto no se recorta aquí; un número, sí."""
    if value is None:
        return CellText("")
    font = measure(style.font)
    if isinstance(value, CellError):
        # Ni ;;; esconde un error.
        return _fitted(CellText(ERROR_TEXTS.get(value.code, value.code)), style, font, width)
    parsed = parsed_format(style)
    if isinstance(value, str):
        return _split(*write_value(value, parsed))
    if isinstance(value, bool):
        # Para el formato, un lógico es un texto; para el ancho, un número.
        shown = _split(*write_value(TRUE if value else FALSE, parsed))
        return _fitted(shown, style, font, width)
    return _number(value, parsed, style, font, width, uses_1904)


def format_code(style: CellStyle) -> str:
    """El formato como lo escribe el archivo. El que solo trae número puede ser de la región."""
    if style.number_format_is_builtin:
        return LOCAL_FORMATS.get(style.number_format_id, style.number_format)
    return style.number_format


def parsed_format(style: CellStyle) -> FormatCode:
    try:
        return parse_format(to_local(format_code(style)) or _GENERAL)
    except FormatError:
        # Un formato que no se entiende no esconde el valor.
        return parse_format(_GENERAL)


def _number(
    value: float,
    parsed: FormatCode,
    style: CellStyle,
    font: FontMeasure,
    width: int,
    uses_1904: bool,
) -> CellText:
    try:
        text, section = write_value(value, parsed)
        if uses_1904 and section is not None and section.is_date:
            text, section = write_value(value + DAYS_TO_1904, parsed)
    except FormatError:
        # Una fecha negativa, o un número que ninguna sección acepta, llena la celda.
        return CellText(_HASH * _room(font, width))
    if section is not None and not section.is_general:
        return _fitted(_split(text, section), style, font, width)
    if not (style.alignment.shrink or style.alignment.rotation):
        sign = font.text("-") if value < 0 else 0
        text = fit_general(value, _room(font, width - sign)) or _HASH * max(1, _room(font, width))
    return CellText(text, section.color if section else None)


def _split(text: str, section: Section | None) -> CellText:
    """Saca del texto la marca del relleno. Si trae varias, vale la última, como en Excel."""
    fill = None
    while (index := text.find(FILL)) >= 0:
        fill = (index, text[index + 1])
        text = text[:index] + text[index + 2 :]
    return CellText(text, section.color if section else None, fill)


def _fitted(shown: CellText, style: CellStyle, font: FontMeasure, width: int) -> CellText:
    """Lo que no es texto y no cabe se ve como #."""
    free = style.alignment.shrink or style.alignment.rotation
    if free or not shown.text or font.text(shown.text) + font.padding <= width:
        return shown
    return CellText(_HASH * _room(font, width), shown.color)


def _room(font: FontMeasure, width: int) -> int:
    """Cuántas cifras caben."""
    return max(0, (width - font.padding) // font.digit)
