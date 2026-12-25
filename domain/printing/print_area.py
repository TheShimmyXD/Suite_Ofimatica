"""Qué filas y columnas de una hoja se imprimen, y cuánto mide cada una en la impresora."""

from __future__ import annotations

from collections.abc import Sequence

from domain.printing.page_setup import PageSetup
from domain.printing.paging import Line, Lines
from domain.printing.printer_metrics import printer_metrics
from domain.sheets.cells import Cell, Sheet
from domain.sheets.display import column_pixels, default_row_pixels
from domain.sheets.fonts import measure
from domain.sheets.lines import has_whole_columns, has_whole_rows
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.styles import CellStyle, Font

_PIXELS_PER_POINT = 96 / 72
# Medido con Calibri 11 y números de fila de hasta tres cifras.
HEAD_WIDTH = 173
# Un texto con otra alineación no se sale hacia la derecha.
_SPILLS_RIGHT = (None, "general", "left", "center", "centerContinuous")


class LineSizes:
    """Lo que mide cada fila y cada columna al 100 %, en puntos de impresora; 0 si está oculta."""

    def __init__(self, sheet: Sheet, normal: Font) -> None:
        """normal es la letra normal del libro."""
        self._sheet, self._normal = sheet, measure(normal)
        self._metrics = printer_metrics(normal)
        self._default_row = self._metrics.height(default_row_pixels(sheet, self._normal))
        self._columns: dict[int, int] = {}
        # Las franjas con los números de fila y las letras de columna, si se imprimen.
        self.heads = HEAD_WIDTH, self._metrics.printed_line

    def row(self, number: int) -> int:
        if self._sheet.is_row_hidden(number):
            return 0
        item = self._sheet.row_formats.get(number)
        if item is None or item.height is None:
            return self._default_row
        # Excel no pasa antes los puntos a píxeles enteros: 32 puntos miden 258 y no 260.
        return self._metrics.height(item.height * _PIXELS_PER_POINT)

    @property
    def last_row(self) -> int:
        """Después de esta no se ve ninguna: una hoja puede esconder todas las que no nombra."""
        if not self._sheet.rows_hidden_by_default:
            return MAX_ROW
        return max(self._sheet.row_formats, default=1)

    def column(self, number: int) -> int:
        if number not in self._columns:
            pixels = column_pixels(self._sheet, number, self._normal)
            self._columns[number] = self._metrics.width(pixels)
        return self._columns[number]

    def rows(self, first: int, last: int) -> list[Line]:
        """Las que se ven."""
        return [Line(at, size) for at in range(first, last + 1) if (size := self.row(at))]

    def columns(self, first: int, last: int) -> list[Line]:
        return [Line(at, size) for at in range(first, last + 1) if (size := self.column(at))]


def printed_lines(
    setup: PageSetup, used: Area | None, sizes: LineSizes
) -> list[tuple[Lines, Lines]]:
    """
    Las filas y las columnas de cada área. used es lo que ocupa el contenido: sin área de impresión
    se imprime desde A1 hasta ahí, y un área de filas o columnas enteras no pasa de ahí.
    """
    areas = setup.areas or ((Area(1, 1, used.bottom, used.right),) if used else ())
    title_rows = sizes.rows(*setup.title_rows) if setup.title_rows else []
    title_columns = sizes.columns(*setup.title_columns) if setup.title_columns else []
    found = []
    for area in areas:
        kept = _within(area, used)
        if kept is None:
            continue
        rows = Lines(sizes.rows(kept.top, kept.bottom), title_rows, setup.row_breaks)
        columns = Lines(sizes.columns(kept.left, kept.right), title_columns, setup.column_breaks)
        if rows.lines and columns.lines:
            found.append((rows, columns))
    return found


def used_to_print(
    sheet: Sheet, styles: Sequence[CellStyle], normal: Font, drawn: tuple[int, int] | None = None
) -> Area | None:
    """
    El rectángulo de lo que se ve impreso: contenido, relleno, borde, los textos que se salen de su
    celda y los dibujos. Una celda vacía que solo tiene otra letra no cuenta. drawn es la última
    fila y la última columna de los dibujos.
    """
    written = _written(sheet, styles, normal)
    if drawn is None:
        return written
    if written is None:
        return Area(1, 1, *drawn)
    return Area(
        written.top, written.left, max(written.bottom, drawn[0]), max(written.right, drawn[1])
    )


def _written(sheet: Sheet, styles: Sequence[CellStyle], normal: Font) -> Area | None:
    """Lo que ocupan las celdas."""
    shows = [
        style.fill.pattern not in (None, "none")
        or style.fill.gradient is not None
        or _has_border(style)
        for style in styles
    ]

    def counts(cell: Cell) -> bool:
        return cell.value is not None or shows[cell.style]

    filled = {
        row: kept
        for row, cells in sheet.rows.items()
        if (kept := [column for column, cell in cells.items() if counts(cell)])
    }
    if not filled:
        return None
    right = max(max(columns) for columns in filled.values())
    return Area(
        min(filled),
        min(min(columns) for columns in filled.values()),
        max(filled),
        max(_reach(sheet, styles, normal, row, right) for row in filled),
    )


def _reach(sheet: Sheet, styles: Sequence[CellStyle], normal: Font, row: int, right: int) -> int:
    """Hasta qué columna llega el último texto de una fila; right si no pasa de ella."""
    column = max((at for at, cell in sheet.rows[row].items() if cell.value is not None), default=0)
    cell = sheet.cell(row, column) if column else None
    if cell is None or not isinstance(cell.value, str):
        return right
    style = styles[cell.style]
    alignment = style.alignment
    if alignment.wrap or alignment.shrink or alignment.horizontal not in _SPILLS_RIGHT:
        return right
    if any(area.contains(Area(row, column, row, column)) for area in sheet.merged):
        return right
    font = measure(normal)
    width = column_pixels(sheet, column, font)
    spare = measure(style.font).text(cell.value) - width
    # Centrado se sale la mitad por cada lado.
    spare = spare if alignment.horizontal in (None, "general", "left") else spare / 2
    while spare > 0 and column < MAX_COLUMN:
        column += 1
        spare -= column_pixels(sheet, column, font)
    return max(right, column)


def _within(area: Area, used: Area | None) -> Area | None:
    """Un área escrita con celdas va entera, aunque esté vacía; la de líneas enteras se recorta."""
    if not (has_whole_rows(area) or has_whole_columns(area)):
        return area
    if used is None:
        return None
    return area.meeting(Area(1, 1, used.bottom, used.right))


def _has_border(style: CellStyle) -> bool:
    border = style.border
    sides = (border.left, border.right, border.top, border.bottom)
    return any(side.style not in (None, "none") for side in sides)
