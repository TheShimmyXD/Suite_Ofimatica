from __future__ import annotations

import json
from pathlib import Path

import pytest

from domain.sheets.cells import Cell, ColumnFormat, Formula, RowFormat, Sheet
from domain.sheets.navigation import edge_of_data
from domain.sheets.references import MAX_ROW, Area, column_number, parse_cell

# Lo que hizo Excel, de juez/bordes.py.
MEASURED = json.loads((Path(__file__).parents[1] / "fixtures/excel_edges.json").read_text())
STEPS = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}


def build(plan: dict) -> Sheet:
    sheet = Sheet(
        merged=[Area.parse(name) for name in plan["merged"]],
        row_formats={row: RowFormat(hidden=True) for row in plan["hidden_rows"]},
        column_formats=[
            ColumnFormat(column_number(name), column_number(name), hidden=True)
            for name in plan["hidden_columns"]
        ],
    )
    for name, value in plan["cells"].items():
        row, column = parse_cell(name)
        is_formula = isinstance(value, str)
        cell = Cell("", formula=Formula(value[1:])) if is_formula else Cell(float(value))
        sheet.rows.setdefault(row, {})[column] = cell
    for name in plan["styled"]:
        row, column = parse_cell(name)
        sheet.rows.setdefault(row, {})[column] = Cell(None, style=1)
    return sheet


@pytest.mark.parametrize("way", STEPS)
@pytest.mark.parametrize("plan", MEASURED, ids=lambda plan: plan["name"])
def test_goes_where_excel_goes(plan, way):
    sheet, ends = build(plan), plan["ends"][way]
    found = {name: edge_of_data(sheet, *parse_cell(name), *STEPS[way]) for name in ends}
    assert found == {name: parse_cell(end) for name, end in ends.items()}
    assert len(ends) >= 36


def test_hidden_until_the_border_stays_on_the_last_visible_row():
    sheet = Sheet(rows={1: {1: Cell(1.0)}}, row_formats={MAX_ROW: RowFormat(hidden=True)})
    assert edge_of_data(sheet, 1, 1, down=1) == (MAX_ROW - 1, 1)
