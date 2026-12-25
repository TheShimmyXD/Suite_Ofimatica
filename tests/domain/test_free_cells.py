"""La siguiente celda libre, comparada con recorrer la hoja celda por celda."""

from __future__ import annotations

import pytest

from domain.sheets import free_cells
from domain.sheets.cells import Cell, ColumnFormat, RowFormat, Sheet
from domain.sheets.references import Area

ROWS, COLUMNS = 9, 8


def small_sheet() -> Sheet:
    return Sheet(
        rows={
            2: {2: Cell(style=1), 5: Cell(style=0)},
            4: {4: Cell(style=3)},
            7: {1: Cell(style=1)},
        },
        merged=[Area(4, 4, 5, 5), Area(7, 6, 7, 7)],
        row_formats={6: RowFormat(style=1), 8: RowFormat(height=30.0)},
        column_formats=[ColumnFormat(6, 7, style=3)],
    )


@pytest.mark.parametrize("by_columns", [False, True])
@pytest.mark.parametrize("backwards", [False, True])
# Qué estilos son libres: los de algunas celdas, o el de todas las que no tienen uno propio.
@pytest.mark.parametrize("free", [{1, 3}, {0}])
def test_it_is_the_same_as_visiting_every_cell(by_columns, backwards, free, monkeypatch):
    monkeypatch.setattr(free_cells, "MAX_ROW", ROWS)
    monkeypatch.setattr(free_cells, "MAX_COLUMN", COLUMNS)
    sheet = small_sheet()

    def is_free(row: int, column: int) -> bool:
        return sheet.style_at(row, column) in free

    def counts(row: int, column: int) -> bool:
        inside = [one for one in sheet.merged if one.contains(Area(row, column, row, column))]
        return is_free(row, column) and all((one.top, one.left) == (row, column) for one in inside)

    order = [(row, column) for row in range(1, ROWS + 1) for column in range(1, COLUMNS + 1)]
    if by_columns:
        order.sort(key=lambda spot: spot[::-1])
    if backwards:
        order.reverse()
    for place, start in enumerate(order):
        round_trip = [*order[place + 1 :], *order[: place + 1]]
        wanted = next(spot for spot in round_trip if counts(*spot))
        found = free_cells.next_free(
            sheet, start, is_free, by_columns=by_columns, backwards=backwards
        )
        assert found == wanted, start


def test_without_free_cells_there_is_nowhere_to_go():
    assert free_cells.next_free(Sheet(), (1, 1), lambda _row, _column: False) is None
