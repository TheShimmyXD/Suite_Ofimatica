from __future__ import annotations

import pytest

from domain.sheets.cells import Cell, ColumnFormat, RowFormat, Sheet
from domain.sheets.references import Area


@pytest.fixture
def sheet() -> Sheet:
    return Sheet(
        rows={2: {2: Cell("b2", style=5), 4: Cell("d2")}, 900: {1: Cell("a900")}, 901: {}},
        merged=[Area.parse("A1:C1"), Area.parse("F1:F9")],
        row_formats={2: RowFormat(style=7), 3: RowFormat(height=30.0)},
        column_formats=[ColumnFormat(1, 3, style=9), ColumnFormat(6, 6, width=20.0)],
    )


@pytest.mark.parametrize(
    ("area", "expected"),
    [
        ("A1:C5", ["b2"]),
        ("D1:D3", ["d2"]),
        # Rango mucho mayor que lo guardado: mismo resultado y mismo orden.
        ("A1:XFD1048576", ["b2", "d2", "a900"]),
        ("G1:H9", []),
    ],
)
def test_cells_in_area(sheet, area, expected):
    assert [cell.value for _, _, cell in sheet.cells_in(Area.parse(area))] == expected


def test_merged_area_that_starts_outside_is_included(sheet):
    assert sheet.merged_in(Area.parse("B1:D4")) == [Area.parse("A1:C1")]


@pytest.mark.parametrize(
    ("row", "column", "style"), [(2, 2, 5), (2, 4, 0), (2, 1, 7), (3, 1, 9), (3, 6, 0), (50, 50, 0)]
)
def test_style_comes_from_cell_then_row_then_column(sheet, row, column, style):
    assert sheet.style_at(row, column) == style


def test_used_area(sheet):
    assert sheet.used_area() == Area(2, 1, 900, 4)
    assert Sheet().used_area() is None
