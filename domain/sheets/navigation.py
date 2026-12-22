"""
A dónde lleva Ctrl+flecha.

Medido en tests/fixtures/excel_edges.json: solo cuenta lo visible; una fórmula que da texto vacío
es una celda llena, y la que solo tiene formato o la tapa una combinada, vacía.
"""

from __future__ import annotations

from collections.abc import Callable

from domain.sheets.cells import Cell, Sheet
from domain.sheets.references import MAX_COLUMN, MAX_ROW


def edge_of_data(
    sheet: Sheet, row: int, column: int, down: int = 0, right: int = 0
) -> tuple[int, int]:
    """
    El borde de los datos desde esa celda, hacia donde digan down o right (1 o -1): el fin de las
    celdas llenas seguidas, la siguiente llena o, si no hay más, el fin de la hoja.
    """
    if down:
        filled = {index for index, cells in sheet.rows.items() if _is_filled(cells.get(column))}
        return _edge(filled, lambda index: _is_row_hidden(sheet, index), row, down, MAX_ROW), column
    cells = sheet.rows.get(row, {})
    filled = {index for index, cell in cells.items() if _is_filled(cell)}
    return row, _edge(
        filled, lambda index: _is_column_hidden(sheet, index), column, right, MAX_COLUMN
    )


def _edge(
    filled: set[int], is_hidden: Callable[[int], bool], start: int, toward: int, last: int
) -> int:
    def following(index: int) -> int | None:
        index += toward
        while 1 <= index <= last and is_hidden(index):
            index += toward
        return index if 1 <= index <= last else None

    near = following(start)
    if near is None:
        return start
    if start in filled and near in filled:
        while near in filled:
            start, near = near, following(near)
        return start
    ahead = [index for index in filled if (index - start) * toward > 0 and not is_hidden(index)]
    if ahead:
        return min(ahead, key=lambda index: abs(index - start))
    border = last if toward > 0 else 1
    while is_hidden(border):
        border -= toward
    return border


def _is_filled(cell: Cell | None) -> bool:
    return cell is not None and (cell.value is not None or cell.formula is not None)


def _is_row_hidden(sheet: Sheet, row: int) -> bool:
    found = sheet.row_formats.get(row)
    return sheet.rows_hidden_by_default if found is None else found.hidden


def _is_column_hidden(sheet: Sheet, column: int) -> bool:
    found = sheet.column_format(column)
    return found is not None and found.hidden
