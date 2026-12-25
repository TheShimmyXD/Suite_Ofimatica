"""Busca y reemplaza un texto en las celdas de una hoja, como el cuadro de Excel."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import cache

from app.book_content import BookContent
from app.calculation import array_areas
from domain.sheets.cell_text import cell_text
from domain.sheets.cells import Cell, Formula, Sheet, Value
from domain.sheets.display import column_pixels
from domain.sheets.editing import EditError, group_firsts, own_formula
from domain.sheets.entry import entry_text, formula_text, read_entry
from domain.sheets.finding import Search
from domain.sheets.fonts import measure
from domain.sheets.history import Change
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle

_TEXT = "@"

Spot = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Replaced:
    """
    Lo que se reemplazó, en cuántas celdas, y dónde se detuvo: en la primera fórmula que habría
    quedado mal escrita. change es None si no cambió nada. arrays son las celdas donde también
    está, pero de una matriz de varias, que la suite no reescribe.
    """

    change: Change | None
    count: int
    stopped_at: Spot | None = None
    arrays: tuple[Spot, ...] = ()


def find_cells(
    content: BookContent, index: int, search: Search, *, in_values: bool = False
) -> list[Spot]:
    """
    Las celdas donde está, por filas: en lo que muestra la barra o, con in_values, en lo que se
    ve, que deja fuera las filas y columnas ocultas, y es #### si el número no cabe.
    """
    content.check_has_cells(index)
    sheet = content.sheet(index)
    texts = _shown_texts(content, sheet) if in_values else _bar_texts(content, sheet)
    return [spot for spot, text in texts if search.is_in(text)]


def replace_cells(
    content: BookContent, index: int, search: Search, new: str, spots: set[Spot] | None = None
) -> Replaced:
    """
    Cambia lo que muestra la barra y lo vuelve a leer como si se escribiera. spots son las celdas
    donde se permite; None, todas.
    """
    content.check_has_cells(index)
    sheet, info, today = content.sheet(index), content.info, date.today()
    contents: dict[Spot, tuple[Value | Formula, int]] = {}
    areas = [
        area for area in array_areas(sheet) if (area.top, area.left) != (area.bottom, area.right)
    ]
    arrays, stopped_at = [], None
    for spot, text in _bar_texts(content, sheet):
        if (spots is not None and spot not in spots) or not search.is_in(text):
            continue
        if any(area.contains(Area(*spot, *spot)) for area in areas):
            arrays.append(spot)
            continue
        style, written = sheet.style_at(*spot), search.replaced(text, new)
        cell = sheet.cell(*spot)
        if cell.formula is None and _has_mark(cell.value, info.styles[style]):
            # El apóstrofo de '12 no se busca, y la celda sigue siendo un texto.
            contents[spot] = written, style
            continue
        try:
            # En una celda con formato Texto también se lee: 12.5 por 7 deja el número 7.
            read_as = info.styles[style]
            if read_as.number_format == _TEXT:
                read_as = CellStyle()
            found = read_entry(written, read_as, today, info.uses_1904_dates)
            if isinstance(found.content, Formula):
                content.check_formula(found.content.text)
        except EditError:
            stopped_at = spot
            break
        if found.number_format is not None:
            style = content.style_with_format(style, found.number_format)
        contents[spot] = found.content, style
    change = content.change_cells(index, contents) if contents else None
    return Replaced(change, len(contents), stopped_at, tuple(arrays))


def _bar_texts(content: BookContent, sheet: Sheet) -> Iterator[tuple[Spot, str]]:
    firsts, info = group_firsts(sheet), content.info
    for row, column, cell in _cells(sheet):
        formula = own_formula(sheet, row, column, firsts)
        if formula is not None and formula.text:
            yield (row, column), formula_text(formula.text)
        elif isinstance(cell.value, str):
            yield (row, column), cell.value
        elif cell.value is not None:
            style = info.styles[cell.style]
            yield (row, column), entry_text(cell.value, style, info.uses_1904_dates)


def _has_mark(value: Value, style: CellStyle) -> bool:
    """Si la barra le pone un apóstrofo a ese texto para que no se lea como otra cosa."""
    return isinstance(value, str) and entry_text(value, style) != value


def _shown_texts(content: BookContent, sheet: Sheet) -> Iterator[tuple[Spot, str]]:
    info = content.info
    font = measure(info.normal_font)
    # Una columna oculta mide 0. En una combinada cuentan todas las suyas.
    pixels = cache(lambda column: column_pixels(sheet, column, font))
    merged = {(area.top, area.left): area for area in sheet.merged}
    for row, column, cell in _cells(sheet):
        if cell.value is None or sheet.is_row_hidden(row) or not pixels(column):
            continue
        last = merged[row, column].right if (row, column) in merged else column
        width = sum(map(pixels, range(column, last + 1)))
        style = info.styles[cell.style]
        yield (row, column), cell_text(cell.value, style, width, info.uses_1904_dates).text


def _cells(sheet: Sheet) -> Iterator[tuple[int, int, Cell]]:
    used: Area | None = sheet.used_area()
    return sheet.cells_in(used) if used else iter(())
