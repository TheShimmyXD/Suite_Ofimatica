"""El libro que está abierto en la ventana y lo que ella puede pedir de él."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.cell_look import StyleView, style_views
from app.workbooks import OpenWorkbook, WorkbookFileError, open_workbook
from domain.sheets.cell_text import cell_text
from domain.sheets.cells import Cell, CellError, RowFormat, Sheet, Value
from domain.sheets.display import (
    column_pixels,
    default_column_pixels,
    default_row_pixels,
    height_pixels,
)
from domain.sheets.editing import own_formula
from domain.sheets.entry import entry_text, formula_text, read_entry
from domain.sheets.fonts import FontMeasure, measure
from domain.sheets.history import Change, History, Snapshot
from domain.sheets.navigation import edge_of_data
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
class EditState:
    unsaved: bool
    can_undo: bool
    can_redo: bool


@dataclass(frozen=True, slots=True)
class BookView:
    name: str
    path: str
    tabs: list[SheetTab]
    state: EditState


@dataclass(frozen=True, slots=True)
class Edited:
    """
    Qué dejó un cambio: en qué hojas cambió algo y qué área tocó, para mostrarla. sheet y area
    son None si no cambió nada. styles es cuántos estilos tiene ya el libro; resized, si alguna
    fila cambió de alto.
    """

    sheets: list[int]
    sheet: int | None
    area: Area | None
    styles: int
    resized: bool
    state: EditState


@dataclass(frozen=True, slots=True)
class CellEntry:
    """Lo que muestra la barra. note dice por qué la suite no calcula la fórmula."""

    text: str
    note: str | None = None


@dataclass(frozen=True, slots=True)
class Spot:
    row: int
    column: int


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
        self._history = History()
        self._lock = threading.Lock()

    def open(self, path: Path) -> BookView:
        """WorkbookFileError si no se puede; el libro que estaba abierto sigue abierto."""
        book = open_workbook(path)
        with self._lock:
            self._book = book
            self._history = History()
            self.requested = None
            return self._view(book)

    def current(self) -> BookView | None:
        with self._lock:
            return self._view(self._book) if self._book else None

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

    def entry(self, index: int, row: int, column: int) -> CellEntry:
        """Lo que muestra la barra de una celda, listo para editarlo."""
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            text = _entry_text(book, sheet, row, column)
            return CellEntry(text, book.why_not_calculated(index, row, column))

    def edge(self, index: int, row: int, column: int, down: int, right: int) -> Spot:
        """A dónde lleva Ctrl+flecha desde una celda: la ventana no tiene toda la hoja."""
        if (down, right) not in {(1, 0), (-1, 0), (0, 1), (0, -1)}:
            raise DeskError("La dirección pedida no es válida.")
        with self._lock:
            return Spot(*edge_of_data(self._sheet(index), row, column, down, right))

    def edit(self, index: int, row: int, column: int, text: str) -> Edited:
        """Escribe en una celda y recalcula. EditError si Excel no admitiría lo escrito."""
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            if text == _entry_text(book, sheet, row, column):
                # Volver a guardar una fórmula igual podría cambiar cómo está escrita.
                return self._edited(book, [], None)
            style = sheet.style_at(row, column)
            uses_1904 = book.info.uses_1904_dates
            found = read_entry(text, book.info.styles[style], date.today(), uses_1904)
            if found.number_format is not None:
                style = book.style_with_format(style, found.number_format)
            if isinstance(found.content, str) and "\n" in found.content:
                style = book.style_with_wrap(style)
            return self._change(book, index, {(row, column): (found.content, style)})

    def clear(self, index: int, area: Area) -> Edited:
        """Borra el contenido del área; los estilos quedan."""
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            filled = {
                (row, column): (None, None)
                for row, column, cell in sheet.cells_in(area)
                if cell.value is not None or cell.formula is not None
            }
            return self._change(book, index, filled)

    def undo(self) -> Edited:
        with self._lock:
            book, history = self._open_book(), self._history
            if not history.done:
                return self._edited(book, [], None)
            change = history.done[-1]
            edited = self._put(book, change, change.before)
            history.undone.append(history.done.pop())
            return self._edited(book, edited, change)

    def redo(self) -> Edited:
        with self._lock:
            book, history = self._open_book(), self._history
            if not history.undone:
                return self._edited(book, [], None)
            change = history.undone[-1]
            edited = self._put(book, change, change.after)
            history.done.append(history.undone.pop())
            return self._edited(book, edited, change)

    def save(self) -> EditState:
        with self._lock:
            book = self._open_book()
            book.save()
            return self._state(book)

    def _change(self, book: OpenWorkbook, index: int, contents: dict) -> Edited:
        change = book.change_cells(index, contents)
        if not change.before.cells:
            return self._edited(book, [], None)
        try:
            sheets = _changed_sheets(book, index)
        except WorkbookFileError:
            # Si no se pudo calcular, el cambio no queda a medias.
            book.put_back(index, change.before)
            raise
        self._history.add(change)
        return self._edited(book, sheets, change)

    def _put(self, book: OpenWorkbook, change: Change, snapshot: Snapshot) -> list[int]:
        book.put_back(change.sheet, snapshot)
        return _changed_sheets(book, change.sheet)

    def _edited(self, book: OpenWorkbook, sheets: list[int], change: Change | None) -> Edited:
        styles, state = len(book.info.styles), self._state(book)
        if change is None:
            return Edited(sheets, None, None, styles, False, state)
        rows, columns = zip(*change.before.cells, strict=True)
        area = Area(min(rows), min(columns), max(rows), max(columns))
        return Edited(sheets, change.sheet, area, styles, change.resizes, state)

    def _state(self, book: OpenWorkbook) -> EditState:
        history = self._history
        return EditState(book.has_changes, bool(history.done), bool(history.undone))

    def _view(self, book: OpenWorkbook) -> BookView:
        tabs = [
            SheetTab(index, sheet.name, sheet.has_cells)
            for index, sheet in enumerate(book.info.sheets)
            if sheet.visibility is Visibility.VISIBLE
        ]
        return BookView(book.path.name, str(book.path), tabs, self._state(book))

    def _open_book(self) -> OpenWorkbook:
        if self._book is None:
            raise DeskError("No hay un libro abierto.")
        return self._book

    def _sheet(self, index: int) -> Sheet:
        book = self._open_book()
        if not 0 <= index < len(book.info.sheets):
            raise DeskError("El libro no tiene esa hoja.")
        return book.sheet(index)


def _changed_sheets(book: OpenWorkbook, index: int) -> list[int]:
    """Recalcula. Las hojas donde cambió algo, contando la editada."""
    return sorted({index} | {i for i, positions in book.recalculate().items() if positions})


def _entry_text(book: OpenWorkbook, sheet: Sheet, row: int, column: int) -> str:
    formula = own_formula(sheet, row, column)
    if formula is not None and formula.text:
        return formula_text(formula.text)
    cell = sheet.cell(row, column)
    style = book.info.styles[sheet.style_at(row, column)]
    return entry_text(cell.value if cell else None, style, book.info.uses_1904_dates)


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
