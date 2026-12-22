"""Cómo se ve una hoja: el texto de cada valor y las medidas en píxeles."""

from __future__ import annotations

import math

from domain.formulas.spanish import FALSE, TRUE, number_to_text
from domain.sheets.cells import CellError, Sheet, Value

# Ancho en píxeles del dígito más ancho de Calibri 11, la fuente normal de un libro nuevo. El
# ancho de columna del archivo se cuenta en esos dígitos (ECMA-376, parte 1, 18.3.1.13).
DIGIT_PIXELS = 7
# Márgenes y línea de la cuadrícula que lleva cada columna (misma sección).
_PADDING_PIXELS = 5
_FRACTIONS = 256
_BASE_WIDTH = 8
# Excel redondea el ancho por defecto hacia arriba a un múltiplo de 8: con 8 dígitos, 64 píxeles.
_DEFAULT_WIDTH_STEP = 8
_DEFAULT_ROW_POINTS = 15.0
_PIXELS_PER_POINT = 96 / 72


def plain_text(value: Value) -> str:
    """El valor sin su formato de número: una fecha se ve como su número de serie."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return TRUE if value else FALSE
    if isinstance(value, float):
        return number_to_text(value)
    return value.code if isinstance(value, CellError) else value


def width_pixels(width: float) -> int:
    """Ancho de columna del archivo, en píxeles."""
    rounding = int(_FRACTIONS / 2 / DIGIT_PIXELS)
    return int((_FRACTIONS * width + rounding) / _FRACTIONS * DIGIT_PIXELS)


def height_pixels(points: float) -> int:
    return round(points * _PIXELS_PER_POINT)


def default_column_pixels(sheet: Sheet) -> int:
    """Ancho de las columnas de las que el archivo no dice nada."""
    if sheet.default_column_width is not None:
        return width_pixels(sheet.default_column_width)
    digits = _BASE_WIDTH if sheet.base_column_width is None else sheet.base_column_width
    pixels = digits * DIGIT_PIXELS + _PADDING_PIXELS
    return math.ceil(pixels / _DEFAULT_WIDTH_STEP) * _DEFAULT_WIDTH_STEP


def default_row_pixels(sheet: Sheet) -> int:
    points = sheet.default_row_height
    return height_pixels(_DEFAULT_ROW_POINTS if points is None else points)
