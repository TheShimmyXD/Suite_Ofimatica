"""
Cuánto mide una fila que se ajusta a su texto, como la deja Excel al editarla.

Medido en tests/fixtures/excel_breaks.json, con las teclas de verdad en el Excel 2024 del autor.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from domain.sheets.cells import Cell, RowFormat, Sheet
from domain.sheets.display import (
    column_pixels,
    default_row_pixels,
    height_pixels,
    indent_pixels,
    pixels_height,
)
from domain.sheets.fonts import FontMeasure, measure
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle

# Lo que Excel deja libre a los lados de un texto ajustado, contando la línea de la cuadrícula.
_MARGINS = 8
# Con letras que piden menos que esto por línea, Excel suma un píxel a la fila.
_SMALL_LINE = 20
# El tope de Excel, en píxeles: 409,5 puntos.
_TALLEST = 546
# Los bordes que le suman un píxel a la fila que los lleva abajo, y a la que los lleva encima.
_THICK = {"thick", "double"}
_WIDE = {
    *_THICK,
    "medium",
    "mediumDashed",
    "mediumDashDot",
    "mediumDashDotDot",
    "slantDashDot",
}
_RX_BREAK = re.compile(r"\r\n|\r|\n")
# Cada palabra lleva los espacios que la siguen: al final de una línea no cuentan.
_RX_WORD = re.compile(r"\s*\S+\s*")


def refits_row(cell: Cell | None, style: CellStyle) -> bool:
    """Si dejar así la celda hace que Excel ajuste su fila. Una fórmula nueva no lo hace."""
    return style.alignment.wrap and (cell is None or cell.formula is None)


def fitted_height(
    sheet: Sheet,
    row: int,
    styles: Sequence[CellStyle],
    normal: FontMeasure,
    skipped: Sequence[Area] = (),
) -> float | None:
    """
    Alto en puntos para que quepa el texto; None es el alto por defecto de la hoja. Las celdas
    de skipped no cuentan.
    """
    fitted = default = default_row_pixels(sheet, normal)
    now = sheet.row_formats.get(row, RowFormat()).height
    cells = sheet.rows.get(row, {})
    merged = sheet.merged_in(Area(row, min(cells), row, max(cells))) if cells else []
    for column, cell in cells.items():
        style = styles[cell.style]
        around = [area for area in merged if area.left <= column <= area.right]
        if any(area.top < area.bottom or area in skipped for area in around):
            continue
        if style.alignment.rotation and now is not None:
            # Lo que mide un texto girado está sin medir: la fila no se encoge.
            fitted = max(fitted, height_pixels(now))
        font, lines = measure(style.font), 1
        # Una combinada en su fila cuenta como una sola línea; en varias, no cuenta. Un número no
        # se parte.
        if style.alignment.wrap and isinstance(cell.value, str) and not around:
            lines = line_count(cell.value, _room(sheet, column, style, normal), font)
        fitted = max(fitted, lines * font.line + (font.line < _SMALL_LINE))
    fitted += border_pixels(sheet, row, styles)
    return None if fitted == default else pixels_height(min(fitted, _TALLEST))


def _room(sheet: Sheet, column: int, style: CellStyle, normal: FontMeasure) -> int | None:
    """Los píxeles para el texto. None en una columna oculta: ahí solo cuentan los saltos."""
    width = column_pixels(sheet, column, normal)
    return width - _MARGINS - indent_pixels(style, normal) if width else None


def border_pixels(sheet: Sheet, row: int, styles: Sequence[CellStyle]) -> int:
    """Lo que los bordes gruesos le suman a una fila."""
    above = [styles[cell.style].border for cell in sheet.rows.get(row - 1, {}).values()]
    here = [styles[cell.style].border for cell in sheet.rows.get(row, {}).values()]
    below = [styles[cell.style].border for cell in sheet.rows.get(row + 1, {}).values()]
    under = any(item.bottom.style in _WIDE for item in here)
    under = under or any(item.top.style in _WIDE for item in below)
    over = any(item.bottom.style in _THICK for item in above)
    return under + (over or any(item.top.style in _THICK for item in here))


def fits_itself(row_format: RowFormat | None) -> bool:
    """Si el alto lo pone Excel: ni lo fijó el autor ni la fila está oculta."""
    return row_format is None or not (row_format.is_fixed or row_format.hidden)


def line_count(text: str, width: int | None, font: FontMeasure) -> int:
    """En cuántas líneas queda un texto ajustado a ese ancho, en píxeles. None es sin límite."""
    parts = _RX_BREAK.split(text)
    return len(parts) if width is None else sum(_paragraph_lines(p, width, font) for p in parts)


def _paragraph_lines(text: str, width: int, font: FontMeasure) -> int:
    if font.text(text) <= width:
        return 1
    count, used = 1, 0
    for word in _RX_WORD.findall(text):
        size = font.text(word.rstrip())
        if used and used + size > width:
            count, used = count + 1, 0
        if size <= width:
            used += font.text(word)
            continue
        # Una palabra más ancha que la columna se parte por letras; al menos una en cada línea.
        for character in word.rstrip():
            step = font.text(character)
            if used and used + step > width:
                count, used = count + 1, 0
            used += step
        used += font.text(word[len(word.rstrip()) :])
    return count
