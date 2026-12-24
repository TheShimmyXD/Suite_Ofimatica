"""
Filas y columnas enteras: cuánto miden al cambiarlas y qué queda dicho de cada una.

Las reglas salen de tests/fixtures/excel_sizes.json, medido en el Excel 2024 del autor.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace

from domain.sheets.cells import ColumnFormat, RowFormat, Sheet
from domain.sheets.editing import EditError
from domain.sheets.fonts import FontMeasure
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

MAX_WIDTH = 255.0
MAX_HEIGHT = 409.5
_PIXELS_PER_POINT = 96 / 72
_FRACTIONS = 256
# Excel guarda el alto en cuartos de píxel, y cada píxel en 15 partes: un cuarto son 4 de ellas.
_QUARTERS = 4
_PARTS_PER_PIXEL, _PARTS_PER_QUARTER, _PARTS_PER_POINT = 15, 4, 20


@dataclass(frozen=True, slots=True)
class LineDefaults:
    """Lo que la hoja dice de las filas y columnas de las que no dice nada."""

    row_height: float | None
    column_width: float | None
    rows_fit_font: bool
    rows_hidden: bool


@dataclass(frozen=True, slots=True)
class LineState:
    """Cómo estaban las filas y columnas de una hoja. rows son solo las que un cambio tocó."""

    columns: tuple[ColumnFormat, ...]
    defaults: LineDefaults
    rows: Mapping[int, RowFormat] = field(default_factory=dict)


def defaults_of(sheet: Sheet) -> LineDefaults:
    return LineDefaults(
        sheet.default_row_height,
        sheet.default_column_width,
        sheet.rows_fit_font,
        sheet.rows_hidden_by_default,
    )


def has_whole_rows(area: Area) -> bool:
    return area.left == 1 and area.right == MAX_COLUMN


def has_whole_columns(area: Area) -> bool:
    return area.top == 1 and area.bottom == MAX_ROW


def pixels_width(pixels: int, font: FontMeasure) -> float:
    """El ancho que va al archivo para que una columna mida esos píxeles."""
    return int(pixels / font.digit * _FRACTIONS) / _FRACTIONS


def typed_width_pixels(characters: float, font: FontMeasure) -> int:
    """Los píxeles de un ancho escrito a mano. EditError si Excel no lo admite."""
    if not 0 <= characters <= MAX_WIDTH:
        raise EditError("El ancho de una columna va de 0 a 255 caracteres.")
    if characters < 1:
        return math.floor(characters * (font.digit + font.padding) + 0.5)
    return math.floor(characters * font.digit + font.padding + 0.5)


def shown_width(pixels: int, font: FontMeasure) -> float:
    """El ancho en caracteres que Excel muestra en su diálogo, con dos decimales."""
    one = font.digit + font.padding
    characters = pixels / one if pixels < one else (pixels - font.padding) / font.digit
    return round(characters, 2)


def typed_height(points: float) -> float:
    """El alto que va al archivo al escribirlo: 25 queda en 24,95 y 20 en 20,1, como en Excel."""
    if not 0 <= points <= MAX_HEIGHT:
        raise EditError("El alto de una fila va de 0 a 409,5 puntos.")
    pixels, quarters = divmod(math.floor(points * _PIXELS_PER_POINT * _QUARTERS + 0.5), _QUARTERS)
    return (pixels * _PARTS_PER_PIXEL + quarters * _PARTS_PER_QUARTER) / _PARTS_PER_POINT


def shown_height(points: float) -> float:
    """El alto que Excel muestra en su diálogo: al cuarto de punto."""
    return round(points * 4) / 4


def changed_columns(
    columns: Iterable[ColumnFormat],
    first: int,
    last: int,
    change: Callable[[ColumnFormat], ColumnFormat],
) -> tuple[ColumnFormat, ...]:
    """
    Los tramos de columnas con change puesto de first a last. A change le llega cada tramo que
    haya ahí, también los que la hoja no nombraba.
    """
    found, place = [], first
    for item in sorted(columns, key=lambda item: item.first):
        start, end = max(item.first, first), min(item.last, last)
        if start > end:
            found.append(item)
            continue
        if item.first < start:
            found.append(replace(item, last=start - 1))
        if place < start:
            found.append(change(ColumnFormat(place, start - 1)))
        found.append(change(replace(item, first=start, last=end)))
        if end < item.last:
            found.append(replace(item, first=end + 1))
        place = end + 1
    if place <= last:
        found.append(change(ColumnFormat(place, last)))
    # Un tramo del que no se dice nada no va, salvo que el archivo ya lo nombrara.
    named = [(item.first, item.last) for item in columns]
    return tuple(
        item
        for item in sorted(found, key=lambda item: item.first)
        if item != ColumnFormat(item.first, item.last)
        or any(start <= item.first <= end for start, end in named)
    )


def column_parts(sheet: Sheet, first: int, last: int) -> list[ColumnFormat]:
    """Las columnas de first a last en tramos iguales, también las que la hoja no nombra."""
    everything = changed_columns(sheet.column_formats, first, last, lambda item: item)
    parts, place = [], first
    for item in everything:
        if item.first < first or item.first > last:
            continue
        if place < item.first:
            parts.append(ColumnFormat(place, item.first - 1))
        parts.append(item)
        place = item.last + 1
    if place <= last:
        parts.append(ColumnFormat(place, last))
    return parts
