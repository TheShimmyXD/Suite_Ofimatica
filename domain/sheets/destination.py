"""
A dónde lleva lo que se escribe en el cuadro de nombres.

Medido en tests/fixtures/excel_status.json. Excel crea un nombre si no conoce el escrito; la suite
no: dice que no lo encuentra.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_number

_RX_SHEET = re.compile(r"(?:'((?:[^']|'')+)'|([^'!]+))!(.+)", re.DOTALL)
_RX_ROWS = re.compile(r"\$?([1-9][0-9]*):\$?([1-9][0-9]*)")
_RX_COLUMNS = re.compile(r"\$?([A-Za-z]{1,3}):\$?([A-Za-z]{1,3})")
# La otra forma de nombrar una celda: fila y columna, F5C3 en español.
_RX_NUMBERED = re.compile(r"[Ff]([1-9][0-9]*)[Cc]([1-9][0-9]*)")


class DestinationError(Exception):
    """No lleva a ninguna parte; el mensaje es para la pantalla."""


@dataclass(frozen=True, slots=True)
class DefinedName:
    """
    Un nombre del libro. text es a lo que se refiere, como está en el archivo; sheet es la
    posición de la hoja que lo define, o None si es de todo el libro. Excel no ofrece los ocultos.
    """

    name: str
    text: str
    sheet: int | None = None
    hidden: bool = False


@dataclass(frozen=True, slots=True)
class Destination:
    """whole es que se eligen filas o columnas enteras."""

    sheet: int
    area: Area
    whole: bool = False


def find_destination(
    text: str, sheets: Sequence[str], names: Sequence[DefinedName], current: int
) -> Destination:
    """sheets son los nombres de las hojas, en orden; current, la que se está viendo."""
    text = text.strip()
    sheet, rest = _split_sheet(text, sheets)
    place = _place(rest)
    if place is not None:
        return Destination(current if sheet is None else sheet, *place)
    found = _find_name(rest, names, sheet, current)
    if found is None:
        raise DestinationError(f"«{text}» no es una celda, un rango ni un nombre de este libro.")
    sheet, rest = _split_sheet(found.text, sheets)
    place = _place(rest)
    if sheet is None or place is None:
        raise DestinationError(f"El nombre «{found.name}» no lleva a un solo rango.")
    return Destination(sheet, *place)


def cell_names(
    sheets: Sequence[str], names: Sequence[DefinedName], current: int
) -> dict[tuple[int, int], str]:
    """Las celdas de la hoja current que tienen nombre propio; con varios, el primero."""
    found: dict[tuple[int, int], str] = {}
    for item in names:
        if item.hidden or item.sheet not in (None, current):
            continue
        sheet, rest = _split_sheet(item.text, sheets)
        place = _place(rest)
        if sheet != current or place is None:
            continue
        area, _ = place
        if (area.top, area.left) == (area.bottom, area.right):
            found.setdefault((area.top, area.left), item.name)
    return found


def _split_sheet(text: str, sheets: Sequence[str]) -> tuple[int | None, str]:
    """La hoja que nombra el texto, si nombra alguna que exista, y lo que le sigue."""
    match = _RX_SHEET.fullmatch(text)
    if match is None:
        return None, text
    wanted = (match.group(1) or match.group(2)).replace("''", "'").casefold()
    for index, name in enumerate(sheets):
        if name.casefold() == wanted:
            return index, match.group(3)
    return None, text


def _place(text: str) -> tuple[Area, bool] | None:
    """El área y si son filas o columnas enteras; None si no es una referencia."""
    if match := _RX_NUMBERED.fullmatch(text):
        row, column = int(match.group(1)), int(match.group(2))
        inside = row <= MAX_ROW and column <= MAX_COLUMN
        return (Area(row, column, row, column), False) if inside else None
    if match := _RX_ROWS.fullmatch(text):
        first, last = sorted(map(int, match.groups()))
        return (Area(first, 1, last, MAX_COLUMN), True) if last <= MAX_ROW else None
    if match := _RX_COLUMNS.fullmatch(text):
        first, last = sorted(map(column_number, match.groups()))
        return (Area(1, first, MAX_ROW, last), True) if last <= MAX_COLUMN else None
    try:
        return Area.parse(text), False
    except ValueError:
        return None


def _find_name(
    text: str, names: Sequence[DefinedName], sheet: int | None, current: int
) -> DefinedName | None:
    """El de la hoja nombrada, o de la que se ve, manda sobre el del libro."""
    wanted = text.casefold()
    found = {item.sheet: item for item in names if item.name.casefold() == wanted}
    return found.get(current if sheet is None else sheet) or found.get(None)
