"""Qué filas y columnas de una hoja se imprimen, y cuánto mide cada una en la impresora."""

from __future__ import annotations

from collections.abc import Sequence

from domain.printing.page_setup import PageSetup
from domain.printing.paging import Line, Lines
from domain.printing.printer_metrics import PrinterMetrics
from domain.sheets.cells import Cell, Sheet
from domain.sheets.display import column_pixels, default_row_pixels, height_pixels
from domain.sheets.fonts import FontMeasure
from domain.sheets.lines import has_whole_columns, has_whole_rows
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle


def printed_lines(
    sheet: Sheet,
    setup: PageSetup,
    used: Area | None,
    normal: FontMeasure,
    metrics: PrinterMetrics,
) -> list[tuple[Lines, Lines]]:
    """
    Las filas y las columnas de cada área. used es lo que ocupa el contenido: sin área de impresión
    se imprime desde A1 hasta ahí, y un área de filas o columnas enteras no pasa de ahí.
    """

    def rows_of(first: int, last: int) -> list[Line]:
        default = default_row_pixels(sheet, normal)
        return [
            Line(row, metrics.height(pixels))
            for row in range(first, last + 1)
            if (pixels := _row_pixels(sheet, row, default))
        ]

    def columns_of(first: int, last: int) -> list[Line]:
        return [
            Line(column, metrics.width(pixels))
            for column in range(first, last + 1)
            if (pixels := column_pixels(sheet, column, normal))
        ]

    areas = setup.areas or ((Area(1, 1, used.bottom, used.right),) if used else ())
    found = []
    for area in areas:
        kept = _within(area, used)
        if kept is None:
            continue
        rows = Lines(
            rows_of(kept.top, kept.bottom),
            rows_of(*setup.title_rows) if setup.title_rows else (),
            setup.row_breaks,
        )
        columns = Lines(
            columns_of(kept.left, kept.right),
            columns_of(*setup.title_columns) if setup.title_columns else (),
            setup.column_breaks,
        )
        if rows.lines and columns.lines:
            found.append((rows, columns))
    return found


def used_to_print(sheet: Sheet, styles: Sequence[CellStyle]) -> Area | None:
    """
    El rectángulo de lo que se ve impreso: contenido, relleno o borde. Una celda vacía que solo
    tiene otra letra no cuenta.
    """
    shows = [style.fill.pattern not in (None, "none") or _has_gradient(style) or _has_border(style)
             for style in styles]  # fmt: skip

    def counts(cell: Cell) -> bool:
        return cell.value is not None or shows[cell.style]

    filled = {
        row: kept
        for row, cells in sheet.rows.items()
        if (kept := [column for column, cell in cells.items() if counts(cell)])
    }
    if not filled:
        return None
    return Area(
        min(filled),
        min(min(columns) for columns in filled.values()),
        max(filled),
        max(max(columns) for columns in filled.values()),
    )


def _within(area: Area, used: Area | None) -> Area | None:
    """Un área escrita con celdas va entera, aunque esté vacía; la de líneas enteras se recorta."""
    if not (has_whole_rows(area) or has_whole_columns(area)):
        return area
    if used is None:
        return None
    return area.meeting(Area(1, 1, used.bottom, used.right))


def _row_pixels(sheet: Sheet, row: int, default: int) -> int:
    """0 si está oculta."""
    if sheet.is_row_hidden(row):
        return 0
    item = sheet.row_formats.get(row)
    return default if item is None or item.height is None else height_pixels(item.height)


def _has_gradient(style: CellStyle) -> bool:
    return style.fill.gradient is not None


def _has_border(style: CellStyle) -> bool:
    border = style.border
    sides = (border.left, border.right, border.top, border.bottom)
    return any(side.style not in (None, "none") for side in sides)
