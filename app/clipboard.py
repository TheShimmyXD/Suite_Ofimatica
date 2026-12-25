"""Copiar, cortar, pegar y rellenar en el libro abierto, también desde y hacia otros programas."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date

from app.desk import WorkbookDesk
from app.desk_views import Edited
from app.pasting import Paste
from app.structure import StructureChange, cut_cells
from app.workbooks import OpenWorkbook
from domain.sheets.cell_text import cell_text
from domain.sheets.cells import Formula
from domain.sheets.editing import EditError
from domain.sheets.entry import Entry, read_entry
from domain.sheets.filling import FillKind
from domain.sheets.formatting import grown_over_merged
from domain.sheets.history import Change
from domain.sheets.pasting import MAX_PASTED, TOO_MANY
from domain.sheets.plain_text import joined_text, split_text
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.styles import CellStyle

# Con este ancho, en píxeles, ningún número sale recortado ni como ####.
_WIDE = 1_000_000


class ClipboardDesk:
    """Lo que la ventana pide al copiar y pegar. Qué se copió lo recuerda ella."""

    def __init__(self, desk: WorkbookDesk) -> None:
        self._desk = desk

    def text(self, index: int, area: Area) -> str:
        """Lo que se lleva a otro programa al copiar un área."""
        return self._desk.read(index, lambda book: copied_text(book, index, area))

    def paste(self, index: int, target: Area, paste: Paste) -> Edited:
        """Pega en target lo copiado de una hoja del libro. EditError si no se puede."""
        self._desk.check_sheet(paste.sheet)
        return self._change(index, lambda book: book.paste_cells(index, target, paste))

    def cut(self, index: int, source: Area, to: int, target: Area) -> Edited:
        """Lleva las celdas de source, de la hoja index, a la hoja to."""
        self._desk.check_sheet(to)

        def order(book: OpenWorkbook) -> tuple[OpenWorkbook, StructureChange | None]:
            protection = self._desk.protection
            protection.check_cells(book, index, source)
            found, change = cut_cells(book, index, source, to, target)
            if change is not None:
                protection.check_cells(book, to, change.area)
                protection.keep_free(book, found, index, source)
            return found, change

        return self._desk.restructure(index, order)

    def fill(self, index: int, source: Area, target: Area, kind: FillKind) -> Edited:
        """Lo que deja arrastrar el controlador de source hasta target."""
        return self._change(index, lambda book: book.fill_cells(index, source, target, kind))

    def fill_below(self, index: int, source: Area) -> Edited:
        """Doble clic en el controlador. Sin cambio si no hay hasta dónde rellenar."""
        return self._change(index, lambda book: book.fill_below(index, source))

    def shrink(self, index: int, source: Area, kept: Area) -> Edited:
        """Lo que borra arrastrar el controlador hacia adentro, de source hasta dejar kept."""
        return self._desk.change(index, lambda book: book.clear_beyond(index, source, kept))

    def repeat(self, index: int, area: Area, *, is_down: bool) -> Edited:
        """Ctrl+D, o Ctrl+J sin is_down."""
        return self._change(index, lambda book: book.repeat_first(index, area, is_down=is_down))

    def paste_text(self, index: int, target: Area, text: str) -> Edited:
        """Escribe un texto de otro programa desde la primera celda de target."""
        return self._desk.change(index, lambda book: paste_text(book, index, target, text))

    def _change(self, index: int, order: Callable[[OpenWorkbook], Change]) -> Edited:
        """En una hoja protegida, lo pegado no cambia qué celdas son libres."""
        protection = self._desk.protection
        return self._desk.change(index, lambda book: protection.keep_formats(book, order(book)))


def copied_text(book: OpenWorkbook, index: int, area: Area) -> str:
    """
    Lo que se ve en el área, sin las filas ni las columnas ocultas. De lo que queda después de la última celda
    con algo no va nada, como en Excel.
    """
    sheet = book.sheet(index)
    used = sheet.used_area()
    if used is None or area.top > used.bottom or area.left > used.right:
        return joined_text([[""]])
    area = replace(area, bottom=min(area.bottom, used.bottom), right=min(area.right, used.right))
    if (area.bottom - area.top + 1) * (area.right - area.left + 1) > MAX_PASTED:
        raise EditError("Son demasiadas celdas: se copian hasta 100 000.")
    info = book.info
    shown = {
        (row, column): cell_text(
            cell.value, info.styles[cell.style], _WIDE, info.uses_1904_dates
        ).text
        for row, column, cell in sheet.cells_in(area)
    }
    columns = [
        column
        for column in range(area.left, area.right + 1)
        if not ((found := sheet.column_format(column)) and found.hidden)
    ]
    return joined_text(
        [shown.get((row, column), "") for column in columns]
        for row in range(area.top, area.bottom + 1)
        if not sheet.is_row_hidden(row)
    )


def paste_text(book: OpenWorkbook, index: int, target: Area, text: str) -> Change:
    """
    Cada trozo se lee como si se escribiera en su celda. Lo que no es una fórmula válida queda
    como texto. EditError si no cabe o cae sobre parte de una combinada.
    """
    rows = split_text(text)
    height, width = len(rows), max(map(len, rows))
    if height * width > MAX_PASTED:
        raise EditError(TOO_MANY)
    sheet, info = book.sheet(index), book.info
    corner = grown_over_merged(sheet, Area(target.top, target.left, target.top, target.left))
    area = Area(corner.top, corner.left, corner.top + height - 1, corner.left + width - 1)
    if area.bottom > MAX_ROW or area.right > MAX_COLUMN:
        raise EditError("Lo copiado no cabe en la hoja desde esa celda.")
    if height * width > 1 and sheet.merged_in(area):
        raise EditError("No se puede pegar este texto sobre una celda combinada.")
    today, contents = date.today(), {}
    for down, row in enumerate(rows):
        for right in range(width):
            spot = area.top + down, area.left + right
            style = sheet.style_at(*spot)
            piece = row[right] if right < len(row) else ""
            found = _read(piece, info.styles[style], today, info.uses_1904_dates)
            if found.number_format is not None:
                style = book.style_with_format(style, found.number_format)
            if isinstance(found.content, str) and "\n" in found.content:
                style = book.style_with_wrap(style)
            contents[spot] = found.content, style
    return replace(book.change_cells(index, contents), area=area)


def _read(text: str, style: CellStyle, today: date, uses_1904: bool) -> Entry:
    if text.startswith("'"):
        # Al pegar, el apóstrofo es parte del texto.
        return Entry(text)
    try:
        found = read_entry(text, style, today, uses_1904)
    except EditError:
        return Entry(text)
    formula = found.content
    if isinstance(formula, Formula) and formula.text.count(")") > text.count(")"):
        # Al teclear se cierran los paréntesis que falten; al pegar, no es una fórmula.
        return Entry(text)
    return found
