"""El bloque de celdas con algo que rodea a otras, y hasta dónde baja un doble clic en el controlador.

Medido con ratón real en tests/fixtures/excel_dragging.json (grupos double, more y last).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from itertools import takewhile

from domain.sheets.cells import Sheet
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area


def surrounding_area(sheet: Sheet, area: Area) -> Area:
    """
    El área, crecida hasta que a su alrededor solo haya celdas vacías. Una celda que la toca en la
    esquina también cuenta.
    """
    before = None
    while before != area:
        before = area
        # Primero todas las filas: así cada columna de al lado se mira pocas veces.
        while area.bottom < MAX_ROW and _has_content(sheet, _beside(area, down=1)):
            area = replace(area, bottom=area.bottom + 1)
        while area.top > 1 and _has_content(sheet, _beside(area, down=-1)):
            area = replace(area, top=area.top - 1)
        while area.right < MAX_COLUMN and _has_content(sheet, _beside(area, right=1)):
            area = replace(area, right=area.right + 1)
        while area.left > 1 and _has_content(sheet, _beside(area, right=-1)):
            area = replace(area, left=area.left - 1)
    return area


def reach_below(sheet: Sheet, source: Area, *, is_filtered: bool = False) -> Area | None:
    """
    Hasta dónde rellena un doble clic en el controlador: el final del bloque de alrededor, sin
    llegar a lo que haya más abajo. Si justo debajo ya hay algo, hasta donde siga seguido, y lo
    reemplaza. Con un filtro puesto (is_filtered), lo de las filas ocultas no cuenta. None si no
    baja.
    """
    if not _has_content(sheet, source):
        return None
    last = surrounding_area(sheet, source).bottom
    lines = [
        row
        for row in range(source.bottom + 1, last + 1)
        if not (is_filtered and sheet.is_row_hidden(row))
    ]
    if not lines:
        return None
    filled = Counter(row for row, _ in _contents(sheet, replace(source, bottom=last)))
    # Se reemplaza solo donde todas las columnas tienen algo; si es una parte, se frena.
    width = source.right - source.left + 1
    wanted = width if filled[lines[0]] == width else 0
    reached = takewhile(lambda row: filled[row] == wanted, lines)
    bottom = max(reached, default=source.bottom)
    return replace(source, bottom=bottom) if bottom > source.bottom else None


def _beside(area: Area, *, down: int = 0, right: int = 0) -> Area:
    """La fila (down) o la columna (right) que toca el área. Las esquinas van en la columna."""
    if down:
        row = area.bottom + 1 if down > 0 else area.top - 1
        return Area(row, area.left, row, area.right)
    column = area.right + 1 if right > 0 else area.left - 1
    return Area(area.top - 1, column, area.bottom + 1, column)


def _has_content(sheet: Sheet, area: Area) -> bool:
    return any(True for _ in _contents(sheet, area))


def _contents(sheet: Sheet, area: Area) -> Iterator[tuple[int, int]]:
    for row, column, cell in sheet.cells_in(area):
        if cell.value is not None or cell.formula is not None:
            yield row, column
