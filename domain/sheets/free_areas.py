"""Qué celdas se pueden editar en una hoja protegida, en rectángulos."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from domain.sheets.cells import Sheet
from domain.sheets.protection import SheetProtection
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

Run = tuple[int, int]


def free_areas(
    sheet: Sheet, protection: SheetProtection, is_locked: Callable[[int], bool]
) -> list[Area]:
    """
    Todas las celdas libres de la hoja, también las vacías, sin repetir ninguna. is_locked lo dice
    de cada estilo.
    """
    opened = [area for one in protection.ranges if one.key is None for area in one.areas]
    known = {*sheet.rows, *sheet.row_formats}
    # Donde una fila puede no ser como la de arriba.
    starts = {1, *known, *(row + 1 for row in known)}
    starts |= {row for one in opened for row in (one.top, one.bottom + 1)}
    found: list[Area] = []
    # Los tramos libres de la fila de antes, con la fila donde empezó cada uno.
    going: dict[Run, int] = {}
    for row in [*sorted(row for row in starts if row <= MAX_ROW), MAX_ROW + 1]:
        runs = set(_free_runs(sheet, row, opened, is_locked)) if row <= MAX_ROW else set()
        for run in going.keys() - runs:
            found.append(Area(going.pop(run), run[0], row - 1, run[1]))
        for run in runs - going.keys():
            going[run] = row
    return sorted(found, key=lambda one: (one.top, one.left))


def _free_runs(
    sheet: Sheet, row: int, opened: Iterable[Area], is_locked: Callable[[int], bool]
) -> list[Run]:
    """Los tramos de columnas libres de una fila."""
    here = [one for one in opened if one.top <= row <= one.bottom]
    starts = {1, *(line for one in sheet.column_formats for line in (one.first, one.last + 1))}
    starts |= {line for column in sheet.rows.get(row, {}) for line in (column, column + 1)}
    starts |= {line for one in here for line in (one.left, one.right + 1)}
    order = sorted(column for column in starts if column <= MAX_COLUMN)
    runs: list[Run] = []
    for first, following in zip(order, [*order[1:], MAX_COLUMN + 1], strict=True):
        if is_locked(sheet.style_at(row, first)) and not any(
            one.left <= first <= one.right for one in here
        ):
            continue
        if runs and runs[-1][1] == first - 1:
            runs[-1] = runs[-1][0], following - 1
        else:
            runs.append((first, following - 1))
    return runs
