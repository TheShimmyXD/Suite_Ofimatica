"""Cómo se ve una hoja: el texto de cada valor y las medidas en píxeles."""

from __future__ import annotations

import math

from domain.formulas.spanish import FALSE, TRUE, number_to_text
from domain.sheets.cells import CellError, Sheet, Value
from domain.sheets.fonts import FontMeasure, measure
from domain.sheets.styles import CellStyle, Font

CALIBRI_11 = measure(Font())

# El ancho de columna del archivo se cuenta en cifras de la fuente normal del libro, con 256
# fracciones (ECMA-376, parte 1, 18.3.1.13).
_FRACTIONS = 256
# Lo que usa el Excel del autor si la hoja no trae sheetFormatPr: 80 píxeles.
_BASE_WIDTH = 10
# Excel redondea el ancho por defecto hacia arriba a un múltiplo de 8: con 8 dígitos, 64 píxeles.
_DEFAULT_WIDTH_STEP = 8
_DEFAULT_ROW_POINTS = 15.0
_PIXELS_PER_POINT = 96 / 72
# ECMA-376, parte 1, 18.8.1.
_SPACES_PER_INDENT = 3


def plain_text(value: Value) -> str:
    """El valor sin su formato de número: una fecha se ve como su número de serie."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return TRUE if value else FALSE
    if isinstance(value, float):
        return number_to_text(value)
    return value.code if isinstance(value, CellError) else value


def width_pixels(width: float, font: FontMeasure = CALIBRI_11) -> int:
    """Ancho de columna del archivo, en píxeles. font es la fuente normal del libro."""
    rounding = int(_FRACTIONS / 2 / font.digit)
    return int((_FRACTIONS * width + rounding) / _FRACTIONS * font.digit)


def height_pixels(points: float) -> int:
    return round(points * _PIXELS_PER_POINT)


def pixels_height(pixels: int) -> float:
    return pixels / _PIXELS_PER_POINT


def indent_pixels(style: CellStyle, normal: FontMeasure) -> int:
    """La sangría se cuenta en espacios de la fuente normal del libro."""
    return style.alignment.indent * _SPACES_PER_INDENT * normal.text(" ")


def column_pixels(sheet: Sheet, column: int, font: FontMeasure = CALIBRI_11) -> int:
    """Ancho de una columna; 0 si está oculta."""
    item = sheet.column_format(column)
    if item is not None and item.hidden:
        return 0
    if item is None or item.width is None:
        return default_column_pixels(sheet, font)
    return width_pixels(item.width, font)


def default_column_pixels(sheet: Sheet, font: FontMeasure = CALIBRI_11) -> int:
    """Ancho de las columnas de las que el archivo no dice nada."""
    if sheet.default_column_width is not None:
        return width_pixels(sheet.default_column_width, font)
    digits = _BASE_WIDTH if sheet.base_column_width is None else sheet.base_column_width
    pixels = digits * font.digit + font.padding
    return math.ceil(pixels / _DEFAULT_WIDTH_STEP) * _DEFAULT_WIDTH_STEP


def default_row_pixels(sheet: Sheet, font: FontMeasure = CALIBRI_11) -> int:
    if sheet.rows_fit_font:
        return max(font.line, sheet.column_line)
    points = sheet.default_row_height
    return height_pixels(_DEFAULT_ROW_POINTS if points is None else points)
