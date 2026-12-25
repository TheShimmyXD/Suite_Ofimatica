"""Las celdas libres de una hoja protegida, comparadas con mirarlas una por una."""

from __future__ import annotations

import pytest

from domain.sheets import free_areas as module
from domain.sheets.cells import Cell, ColumnFormat, RowFormat, Sheet
from domain.sheets.free_areas import free_areas
from domain.sheets.protection import EditableRange, SheetProtection
from domain.sheets.protection_key import ProtectionKey
from domain.sheets.references import Area

ROWS, COLUMNS = 13, 8
RANGES = (
    # El segundo termina entre filas que no tienen nada propio.
    EditableRange("abierto", (Area(3, 2, 4, 3), Area(10, 5, 11, 8))),
    EditableRange("con clave", (Area(1, 1, 1, 1),), ProtectionKey(old="C6AE")),
)


def small_sheet() -> Sheet:
    return Sheet(
        rows={
            2: {2: Cell(style=1), 5: Cell(style=0)},
            4: {4: Cell(style=3)},
            7: {1: Cell(style=1)},
        },
        row_formats={6: RowFormat(style=1), 8: RowFormat(height=30.0)},
        column_formats=[ColumnFormat(6, 7, style=3)],
    )


@pytest.mark.parametrize("ranges", [(), RANGES])
# Qué estilos son libres: los de algunas celdas, el de las que no tienen uno propio, o ninguno.
@pytest.mark.parametrize("free", [{1, 3}, {0}, set(), {0, 1, 3}])
def test_they_are_the_cells_that_can_be_edited(ranges, free, monkeypatch):
    monkeypatch.setattr(module, "MAX_ROW", ROWS)
    monkeypatch.setattr(module, "MAX_COLUMN", COLUMNS)
    sheet, protection = small_sheet(), SheetProtection(frozenset(), ranges=ranges)
    found = free_areas(sheet, protection, lambda style: style not in free)
    listed = [
        (row, column)
        for one in found
        for row in range(one.top, one.bottom + 1)
        for column in range(one.left, one.right + 1)
    ]
    wanted = [
        (row, column)
        for row in range(1, ROWS + 1)
        for column in range(1, COLUMNS + 1)
        if sheet.style_at(row, column) in free or protection.opens(Area(row, column, row, column))
    ]
    assert sorted(listed) == wanted


def test_equal_rows_and_neighbors_are_one_area():
    sheet = Sheet(rows={row: {2: Cell(style=1), 3: Cell(style=3)} for row in range(3, 40)})
    found = free_areas(sheet, SheetProtection(frozenset()), lambda style: style not in (1, 3))
    assert found == [Area(3, 2, 39, 3)]
