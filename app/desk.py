"""El libro que está abierto en la ventana y lo que ella puede pedir de él."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import CellError, Sheet, Value
from domain.sheets.display import (
    default_column_pixels,
    default_row_pixels,
    height_pixels,
    plain_text,
    width_pixels,
)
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
class SheetLayout:
    """Medidas de una hoja, en píxeles. rows y columns son la última fila y columna usadas."""

    rows: int
    columns: int
    row_size: int
    column_size: int
    row_bands: list[Band]
    column_bands: list[Band]
    merged: list[Area]


@dataclass(frozen=True, slots=True)
class CellView:
    row: int
    column: int
    text: str
    # number, text, logical o error: de eso depende la alineación.
    kind: str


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
            return _sheet_layout(self._sheet(index))

    def cells(self, index: int, area: Area) -> list[CellView]:
        """Las celdas con contenido del área."""
        if (area.bottom - area.top + 1) * (area.right - area.left + 1) > MAX_AREA_CELLS:
            raise DeskError("El rango pedido es demasiado grande.")
        with self._lock:
            return [
                CellView(row, column, plain_text(cell.value), _kind(cell.value))
                for row, column, cell in self._sheet(index).cells_in(area)
                if cell.value is not None
            ]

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


def _sheet_layout(sheet: Sheet) -> SheetLayout:
    used = sheet.used_area()
    row_size, column_size = default_row_pixels(sheet), default_column_pixels(sheet)
    rows = [
        Band(row, row, _size(item.hidden, item.height, row_size, height_pixels))
        for row, item in sorted(sheet.row_formats.items())
        if item.hidden or item.height is not None
    ]
    columns = [
        Band(item.first, item.last, _size(item.hidden, item.width, column_size, width_pixels))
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
    )


def _size(hidden: bool, measure: float | None, default: int, to_pixels) -> int:
    if hidden:
        return 0
    return default if measure is None else to_pixels(measure)


def _kind(value: Value) -> str:
    if isinstance(value, bool):
        return "logical"
    if isinstance(value, float):
        return "number"
    return "error" if isinstance(value, CellError) else "text"
