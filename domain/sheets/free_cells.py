"""A qué celda libre lleva una tecla en una hoja protegida (medido en Excel el 2026-12-24)."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from domain.sheets.cells import Sheet
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

Spot = tuple[int, int]


def next_free(
    sheet: Sheet,
    start: Spot,
    is_free: Callable[[int, int], bool],
    *,
    by_columns: bool = False,
    backwards: bool = False,
) -> Spot | None:
    """
    La celda libre que sigue a start, fila por fila o, con by_columns, columna por columna. Al
    terminar la hoja sigue desde el comienzo, y puede volver a start. De una combinada solo cuenta
    la primera. None si no hay ninguna.
    """
    # Se recorre por líneas: filas o, con by_columns, columnas. place es la posición en la línea.
    line, place = reversed(start) if by_columns else start
    last_line, last_place = (MAX_COLUMN, MAX_ROW) if by_columns else (MAX_ROW, MAX_COLUMN)
    lines = _known_columns(sheet) if by_columns else _known_rows(sheet)
    step = -1 if backwards else 1

    def first_in(at: int, after: int | None) -> Spot | None:
        for one in _stops(_known_in(sheet, at, by_columns), last_place, after, step):
            row, column = (one, at) if by_columns else (at, one)
            if is_free(row, column) and not _is_covered(sheet, row, column):
                return row, column
        return None

    if found := first_in(line, place):
        return found
    following = _stops(lines, last_line, line, step)
    # Las que quedan al otro lado, y al final la misma línea desde su comienzo.
    wrapped = [one for one in _stops(lines, last_line, None, step) if one not in set(following)]
    return next((found for one in [*following, *wrapped] if (found := first_in(one, None))), None)


def _stops(known: Iterable[int], last: int, after: int | None, step: int) -> list[int]:
    """
    Dónde hay que mirar, en orden. Entre dos posiciones conocidas todas son iguales, así que
    basta con sus vecinas.
    """
    near = {one + side for one in known for side in (-1, 0, 1)} | {1, last}
    if after is not None:
        near.add(after + step)
        near = {one for one in near if (one - after) * step > 0}
    return sorted((one for one in near if 1 <= one <= last), reverse=step < 0)


def _known_rows(sheet: Sheet) -> set[int]:
    joined = (line for one in sheet.merged for line in (one.top, one.bottom))
    return {*sheet.rows, *sheet.row_formats, *joined}


def _known_columns(sheet: Sheet) -> set[int]:
    return _bands(sheet).union(*(cells.keys() for cells in sheet.rows.values()))


def _bands(sheet: Sheet) -> set[int]:
    joined = (line for one in sheet.merged for line in (one.left, one.right))
    return {*(line for one in sheet.column_formats for line in (one.first, one.last)), *joined}


def _known_in(sheet: Sheet, line: int, by_columns: bool) -> set[int]:
    """Las posiciones de una línea que pueden no ser como sus vecinas."""
    if not by_columns:
        return _bands(sheet) | sheet.rows.get(line, {}).keys()
    joined = (one for item in sheet.merged for one in (item.top, item.bottom))
    stored = (row for row, cells in sheet.rows.items() if line in cells)
    return {*stored, *sheet.row_formats, *joined}


def _is_covered(sheet: Sheet, row: int, column: int) -> bool:
    spot = Area(row, column, row, column)
    return any(one.contains(spot) and (one.top, one.left) != (row, column) for one in sheet.merged)
