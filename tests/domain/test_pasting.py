"""Lo que no trae el banco de Excel sobre pegar: grupos, estilos de columna, matrices y topes."""

from __future__ import annotations

import pytest

from domain.sheets.cells import (
    Cell,
    ColumnFormat,
    Formula,
    FormulaKind,
    RowFormat,
    Sheet,
)
from domain.sheets.editing import EditError
from domain.sheets.pasting import MAX_PASTED, Copied, PasteKind, planned_paste
from domain.sheets.references import MAX_ROW, Area


def paste(sheet: Sheet, source: str, target: str, kind: PasteKind = PasteKind.ALL, **more: bool):
    return planned_paste(Copied(sheet, Area.parse(source)), sheet, Area.parse(target), kind, **more)


def test_shared_formula_is_pasted_with_its_own_text() -> None:
    group = Area.parse("B1:B3")
    sheet = Sheet({
        1: {2: Cell(2.0, Formula("A1*2", FormulaKind.SHARED, group, 0))},
        3: {2: Cell(6.0, Formula("", FormulaKind.SHARED, None, 0))},
    })  # fmt: skip
    assert paste(sheet, "B3", "D5").cells == {(5, 4): Cell(None, Formula("C5*2"))}


def test_formats_leave_a_shared_formula_with_its_own_text() -> None:
    group = Area.parse("B1:B3")
    sheet = Sheet({
        1: {1: Cell(1.0, style=4), 2: Cell(2.0, Formula("A1*2", FormulaKind.SHARED, group, 0))},
        3: {2: Cell(6.0, Formula("", FormulaKind.SHARED, None, 0))},
    })  # fmt: skip
    found = paste(sheet, "A1", "B3", PasteKind.FORMATS).cells
    assert found == {(3, 2): Cell(6.0, Formula("A3*2"), 4)}


def test_style_of_a_column_is_pasted_and_also_covered() -> None:
    sheet = Sheet({1: {1: Cell(1.0)}}, column_formats=[ColumnFormat(3, 3, style=5)])
    assert paste(sheet, "C1:C2", "E1").cells == {(1, 5): Cell(style=5), (2, 5): Cell(style=5)}
    # Lo copiado no tiene estilo: hay que guardarlo, o se vería el de la columna.
    assert paste(sheet, "A1:A2", "C1").cells == {(1, 3): Cell(1.0), (2, 3): Cell()}


def test_style_of_a_row_is_pasted() -> None:
    sheet = Sheet(row_formats={2: RowFormat(style=7)})
    assert paste(sheet, "A1:B2", "D5").cells == {(6, 4): Cell(style=7), (6, 5): Cell(style=7)}


def test_array_is_not_copied_but_its_values_are() -> None:
    area = Area.parse("A1:A2")
    array = Formula("B1:B2*2", FormulaKind.ARRAY, area)
    sheet = Sheet({1: {1: Cell(2.0, array)}, 2: {1: Cell(4.0)}})
    with pytest.raises(EditError, match="matricial"):
        paste(sheet, "A1:A2", "D1")
    found = paste(sheet, "A1:A2", "D1", PasteKind.VALUES).cells
    assert found == {(1, 4): Cell(2.0), (2, 4): Cell(4.0)}


def test_array_is_covered_whole_or_not_at_all() -> None:
    area = Area.parse("A1:A2")
    sheet = Sheet(
        {1: {1: Cell(2.0, Formula("B1:B2*2", FormulaKind.ARRAY, area))}, 2: {1: Cell(4.0)}}
    )
    assert paste(sheet, "D1:D2", "A1").cells == {(1, 1): None, (2, 1): None}
    with pytest.raises(EditError, match="matriz"):
        paste(sheet, "D1", "A2")


def test_paste_out_of_the_sheet_is_rejected() -> None:
    with pytest.raises(EditError, match="no cabe"):
        paste(Sheet(), "A1:A2", f"B{MAX_ROW}")


def test_too_many_cells_are_rejected() -> None:
    sheet = Sheet({1: {1: Cell(1.0)}})
    assert len(paste(sheet, "A1", f"C1:C{MAX_PASTED}").cells) == MAX_PASTED
    with pytest.raises(EditError, match="demasiadas"):
        paste(sheet, "A1", f"C1:C{MAX_PASTED + 1}")
    with pytest.raises(EditError, match="demasiadas"):
        paste(sheet, "A1", f"C1:C{MAX_ROW}")


def test_everything_hidden_by_the_filter_is_rejected() -> None:
    sheet = Sheet({2: {1: Cell(1.0)}}, row_formats={2: RowFormat(hidden=True)})
    with pytest.raises(EditError, match="filtro"):
        planned_paste(Copied(sheet, Area.parse("A2"), True), sheet, Area.parse("C1"))
    # Sin filtro, una fila oculta a mano se copia.
    assert paste(sheet, "A2", "C1").cells == {(1, 3): Cell(1.0)}


def test_pasting_does_not_touch_the_sheet() -> None:
    sheet = Sheet({1: {1: Cell(1.0)}}, merged=[Area.parse("C1:D2")])
    plan = paste(sheet, "A1:B2", "C1")
    assert plan.merged == []
    assert sheet.merged == [Area.parse("C1:D2")] and sheet.rows == {1: {1: Cell(1.0)}}
