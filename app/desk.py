"""El libro que está abierto en la ventana y lo que ella puede pedir de él."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

from app.cell_look import StyleView, style_views
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cell_text import cell_text
from domain.sheets.cells import Cell, CellError, RowFormat, Sheet, Value
from domain.sheets.display import (
    column_pixels,
    default_column_pixels,
    default_row_pixels,
    height_pixels,
)
from domain.sheets.fonts import FontMeasure, measure
from domain.sheets.references import Area
from domain.sheets.workbook import Visibility

logger = logging.getLogger(__name__)

# Más de lo que cabe en una pantalla grande: la ventana pide lo que se ve, no la hoja entera.
MAX_AREA_CELLS = 20_000


class DeskError(Exception):
    """Un pedido que no se puede atender; el mensaje es para la pantalla."""


@dataclass(frozen=True, slots=True)
class SheetTab:
    """Una pestaña. index es su posición en el libro, contando las ocultas."""

    index: int
    name: str
    has_cells: bool


@dataclass(frozen=True, slots=True)
class BookView:
    name: str
    path: str
    tabs: list[SheetTab]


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


@dataclass(frozen=True, slots=True)
class CellView:
    """style es la posición en la lista de estilos. color y fill son los de CellText."""

    row: int
    column: int
    text: str
    # number, text, logical, error o empty: de eso depende la alineación.
    kind: str
    style: int
    color: str | None = None
    fill: tuple[int, str] | None = None


class WorkbookDesk:
    """
    Un libro abierto a la vez. La API atiende cada pedido en un hilo distinto y el libro no
    está hecho para eso: el candado los pone en fila.
    """

    def __init__(self, requested: Path | None = None) -> None:
        # El libro con que se lanzó la ventana. Lo abre ella, y así un error se ve en la pantalla.
        self.requested = requested
        self._book: OpenWorkbook | None = None
        self._lock = threading.Lock()

    def open(self, path: Path) -> BookView:
        """WorkbookFileError si no se puede; el libro que estaba abierto sigue abierto."""
        book = open_workbook(path)
        with self._lock:
            self._book = book
            self.requested = None
            return _book_view(book)

    def current(self) -> BookView | None:
        with self._lock:
            return _book_view(self._book) if self._book else None

    def layout(self, index: int) -> SheetLayout:
        with self._lock:
            sheet = self._sheet(index)
            return _sheet_layout(sheet, measure(self._open_book().info.normal_font))

    def styles(self) -> list[StyleView]:
        with self._lock:
            return style_views(self._open_book().info)

    def cells(self, index: int, area: Area) -> list[CellView]:
        """Las celdas del área con contenido o con un estilo propio."""
        if (area.bottom - area.top + 1) * (area.right - area.left + 1) > MAX_AREA_CELLS:
            raise DeskError("El rango pedido es demasiado grande.")
        with self._lock:
            return _cell_views(self._open_book(), self._sheet(index), area)

    def recalculate(self) -> list[int]:
        """Pone al día las fórmulas. Devuelve en qué hojas cambió algún valor."""
        with self._lock:
            changed = self._open_book().recalculate()
        return sorted(index for index, positions in changed.items() if positions)

    def _open_book(self) -> OpenWorkbook:
        if self._book is None:
            raise DeskError("No hay un libro abierto.")
        return self._book

    def _sheet(self, index: int) -> Sheet:
        book = self._open_book()
        if not 0 <= index < len(book.info.sheets):
            raise DeskError("El libro no tiene esa hoja.")
        return book.sheet(index)


def _book_view(book: OpenWorkbook) -> BookView:
    tabs = [
        SheetTab(index, sheet.name, sheet.has_cells)
        for index, sheet in enumerate(book.info.sheets)
        if sheet.visibility is Visibility.VISIBLE
    ]
    return BookView(book.path.name, str(book.path), tabs)


def _cell_views(book: OpenWorkbook, sheet: Sheet, area: Area) -> list[CellView]:
    info = book.info
    font = measure(info.normal_font)
    # Lo que se ve de un número depende del ancho, y en una combinada cuentan todas sus columnas.
    widths = {
        column: column_pixels(sheet, column, font) for column in range(area.left, area.right + 1)
    }
    merged = {
        (item.top, item.left): sum(
            column_pixels(sheet, column, font) for column in range(item.left, item.right + 1)
        )
        for item in sheet.merged_in(area)
    }

    def view(row: int, column: int, cell: Cell) -> CellView:
        width = merged.get((row, column), widths[column])
        shown = cell_text(cell.value, info.styles[cell.style], width, info.uses_1904_dates)
        color = info.palette.css_of_format(shown.color)
        return CellView(row, column, shown.text, _kind(cell.value), cell.style, color, shown.fill)

    return [
        view(row, column, cell)
        for row, column, cell in sheet.cells_in(area)
        if cell.value is not None or cell.style
    ]


def _sheet_layout(sheet: Sheet, font: FontMeasure) -> SheetLayout:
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
    )


def _row_size(item: RowFormat, default: int) -> int:
    if item.hidden:
        return 0
    return default if item.height is None else height_pixels(item.height)


def _kind(value: Value) -> str:
    if value is None:
        return "empty"
    if isinstance(value, bool):
        return "logical"
    if isinstance(value, float):
        return "number"
    return "error" if isinstance(value, CellError) else "text"
