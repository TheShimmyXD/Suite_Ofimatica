from __future__ import annotations

import pytest

from domain.sheets.cells import Cell, Formula, FormulaKind, RowFormat, Sheet, Table
from domain.sheets.editing import EditError, set_cell
from domain.sheets.references import Area


def shared(text: str = "", area: str | None = None) -> Formula:
    return Formula(text, FormulaKind.SHARED, Area.parse(area) if area else None, 0)


def test_value_keeps_the_style():
    sheet = Sheet(rows={1: {1: Cell("viejo", style=4)}}, row_formats={2: RowFormat(style=7)})
    assert set_cell(sheet, 1, 1, 3) == {(1, 1)}
    assert sheet.cell(1, 1) == Cell(3.0, None, 4)
    set_cell(sheet, 2, 5, True)
    assert sheet.cell(2, 5) == Cell(True, None, 7)


def test_deleting_keeps_the_style_and_an_empty_cell_does_nothing():
    sheet = Sheet(rows={1: {1: Cell("viejo", style=4)}})
    assert set_cell(sheet, 1, 1, None) == {(1, 1)}
    assert sheet.cell(1, 1) == Cell(None, None, 4)
    assert set_cell(sheet, 9, 9, None) == set()


def test_editing_the_first_cell_of_a_shared_group_frees_the_others():
    sheet = Sheet(
        rows={
            1: {1: Cell(2.0, shared("B1*$C$1", "A1:A3"))},
            2: {1: Cell(4.0, shared())},
            3: {1: Cell(6.0, shared())},
        }
    )
    assert set_cell(sheet, 1, 1, 5) == {(1, 1), (2, 1), (3, 1)}
    assert sheet.cell(2, 1) == Cell(4.0, Formula("B2*$C$1"))
    assert sheet.cell(3, 1) == Cell(6.0, Formula("B3*$C$1"))


def test_editing_another_cell_of_the_group_leaves_it_alone():
    sheet = Sheet(rows={1: {1: Cell(2.0, shared("B1", "A1:A2"))}, 2: {1: Cell(4.0, shared())}})
    assert set_cell(sheet, 2, 1, 5) == {(2, 1)}
    assert sheet.cell(1, 1).formula.text == "B1"


@pytest.fixture
def guarded() -> Sheet:
    matrix = Formula("B1:B2*2", FormulaKind.ARRAY, Area.parse("A1:A2"))
    single = Formula("SUM(B1:B2)", FormulaKind.ARRAY, Area.parse("C1"))
    return Sheet(
        rows={1: {1: Cell(1.0, matrix), 3: Cell(1.0, single)}, 2: {1: Cell(2.0)}},
        merged=[Area.parse("E1:F2")],
        tables=[Table(Area.parse("H1:I5"), total_rows=1)],
    )


@pytest.mark.parametrize(
    "spot", [(1, 1), (2, 1), (1, 6), (2, 5), (1, 8), (5, 9), (0, 1), (1, 16_385)]
)
def test_forbidden_cells(guarded, spot):
    with pytest.raises(EditError):
        set_cell(guarded, *spot, 1)


@pytest.mark.parametrize("spot", [(1, 3), (1, 5), (2, 8), (6, 8)])
def test_allowed_cells_next_to_forbidden_ones(guarded, spot):
    assert set_cell(guarded, *spot, 1) == {spot}


@pytest.mark.parametrize("content", [Formula(" "), "x" * 32_768, float("nan"), float("inf")])
def test_bad_content(content):
    with pytest.raises(EditError):
        set_cell(Sheet(), 1, 1, content)


@pytest.mark.parametrize(("area", "fits"), [("B2", True), ("B3", False), ("B2:B3", False)])
def test_only_an_array_of_its_own_cell_is_written(area, fits):
    sheet, formula = Sheet(), Formula("SUM(A1:A2)", FormulaKind.ARRAY, Area.parse(area))
    if fits:
        assert set_cell(sheet, 2, 2, formula) == {(2, 2)}
        assert sheet.cell(2, 2).formula == formula
        return
    with pytest.raises(EditError):
        set_cell(sheet, 2, 2, formula)
