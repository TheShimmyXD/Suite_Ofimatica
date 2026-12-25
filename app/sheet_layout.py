"""Las medidas de una hoja en píxeles, para que la ventana ponga cada cosa en su sitio."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from domain.sheets.cells import RowFormat, Sheet
from domain.sheets.display import (
    column_pixels,
    default_column_pixels,
    default_row_pixels,
    height_pixels,
)
from domain.sheets.drawings import Drawing
from domain.sheets.fonts import FontMeasure
from domain.sheets.references import Area

_RULE_NAMES = {
    "colorScale": "escalas de color",
    "iconSet": "conjuntos de iconos",
    "top10": "valores más altos o más bajos",
    "aboveAverage": "por encima o por debajo del promedio",
    "uniqueValues": "valores únicos",
    "timePeriod": "fechas",
    **dict.fromkeys(("containsText", "notContainsText", "beginsWith", "endsWith"), "texto"),
    **dict.fromkeys(("containsBlanks", "notContainsBlanks"), "celdas vacías"),
    **dict.fromkeys(("containsErrors", "notContainsErrors"), "errores"),
    **dict.fromkeys(("cellIs", "expression", "dataBar"), "fórmulas que la suite no calcula"),
}


@dataclass(frozen=True, slots=True)
class Band:
    """Filas o columnas seguidas con la misma medida. size 0 es que están ocultas."""

    first: int
    last: int
    size: int


@dataclass(frozen=True, slots=True)
class StyleBand:
    """Filas o columnas seguidas con el mismo estilo, para donde no hay celda guardada."""

    first: int
    last: int
    style: int


@dataclass(frozen=True, slots=True)
class ProtectionView:
    """
    Lo que la ventana sabe de una hoja protegida: qué celdas deja elegir y cuáles deja editar.
    free no cambia mientras siga protegida. why es lo que se dice al escribir en las demás.
    """

    selects_locked: bool
    selects_free: bool
    free: list[Area]
    why: str


@dataclass(frozen=True, slots=True)
class FilterView:
    """
    Un filtro: sus flechas van en la primera fila del área. filtering, qué columnas filtran;
    in_table, que es de una tabla y no de la hoja.
    """

    area: Area
    filtering: list[int]
    in_table: bool = False


@dataclass(frozen=True, slots=True)
class SheetLayout:
    """
    Medidas de una hoja, en píxeles. rows y columns son la última fila y columna usadas;
    frozen_rows y frozen_columns, la última fija.
    """

    rows: int
    columns: int
    row_size: int
    column_size: int
    row_bands: list[Band]
    column_bands: list[Band]
    merged: list[Area]
    row_styles: list[StyleBand]
    column_styles: list[StyleBand]
    frozen_rows: int
    frozen_columns: int
    shows_grid: bool
    # De atrás hacia adelante.
    drawings: tuple[Drawing, ...]
    # El guardado en el libro, en porcentaje. Las medidas de aquí son las del 100.
    zoom: int
    # Qué formato condicional tiene que no se ve; None si se ve todo.
    rules_note: str | None = None
    # None si la hoja no está protegida.
    protection: ProtectionView | None = None
    filters: list[FilterView] = field(default_factory=list)


def sheet_layout(sheet: Sheet, font: FontMeasure, drawings: tuple[Drawing, ...]) -> SheetLayout:
    """font es la fuente normal del libro."""
    used = sheet.used_area()
    row_size, column_size = default_row_pixels(sheet, font), default_column_pixels(sheet, font)
    rows = [
        Band(row, row, _row_size(item, row_size))
        for row, item in sorted(sheet.row_formats.items())
        if item.hidden or item.height is not None
    ]
    columns = [
        Band(item.first, item.last, column_pixels(sheet, item.first, font))
        for item in sorted(sheet.column_formats, key=lambda item: item.first)
        if item.hidden or item.width is not None
    ]
    return SheetLayout(
        rows=used.bottom if used else 0,
        columns=used.right if used else 0,
        row_size=0 if sheet.rows_hidden_by_default else row_size,
        column_size=column_size,
        row_bands=rows,
        column_bands=columns,
        merged=list(sheet.merged),
        row_styles=[
            StyleBand(row, row, item.style)
            for row, item in sorted(sheet.row_formats.items())
            if item.style
        ],
        column_styles=[StyleBand(*item) for item in sheet.column_styles()],
        frozen_rows=sheet.frozen_rows,
        frozen_columns=sheet.frozen_columns,
        shows_grid=sheet.shows_grid,
        drawings=drawings,
        zoom=sheet.zoom,
    )


def rules_note(kinds: Sequence[str]) -> str | None:
    """kinds son los tipos de regla que no se muestran, con el nombre que les da el archivo."""
    if not kinds:
        return None
    names = sorted({_RULE_NAMES.get(kind, "otras reglas") for kind in kinds})
    return f"Formato condicional que no se muestra: {', '.join(names)}. Al guardar se conserva."


def row_pixels(sheet: Sheet, row: int, font: FontMeasure) -> int:
    """Alto de una fila; 0 si está oculta."""
    item, default = sheet.row_formats.get(row), default_row_pixels(sheet, font)
    if item is None:
        return 0 if sheet.rows_hidden_by_default else default
    return _row_size(item, default)


def _row_size(item: RowFormat, default: int) -> int:
    if item.hidden:
        return 0
    return default if item.height is None else height_pixels(item.height)
