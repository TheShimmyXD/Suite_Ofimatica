"""Lo que helping.xlsx no tiene; los casos medidos en Excel están en tests/app/test_auto_sum.py."""

from __future__ import annotations

from domain.formulas.auto_sum import MAX_FILLED, Total, adds_the_same, auto_sum
from domain.sheets.cells import Cell, Formula, FormulaKind, Sheet
from domain.sheets.references import Area


def test_a_subtotal_in_a_shared_group_is_seen() -> None:
    # La fórmula de B3 solo guarda el número de su grupo; el texto está en A3.
    shared = Formula("SUM(A1:A2)", FormulaKind.SHARED, Area(3, 1, 3, 2), 0)
    sheet = Sheet(
        rows={
            1: {1: Cell(1.0), 2: Cell(4.0)},
            2: {1: Cell(2.0), 2: Cell(5.0)},
            3: {1: Cell(3.0, shared), 2: Cell(9.0, Formula("", FormulaKind.SHARED, None, 0))},
            4: {2: Cell(6.0)},
        }
    )
    found = auto_sum(sheet, Area(5, 2, 5, 2), (5, 2))
    assert found.totals == (Total(5, 2, (Area(4, 2, 4, 2),)),)


def test_a_whole_empty_column_is_not_filled() -> None:
    sheet = Sheet(rows={1: {1: Cell(1.0)}})
    found = auto_sum(sheet, Area(1, 2, MAX_FILLED + 1, 2), (1, 2))
    assert found.is_draft
    assert found.totals == (Total(1, 2, (Area(1, 1, 1, 1),)),)


def test_the_same_sum_may_be_written_in_two_ways() -> None:
    total = Total(2, 1, (Area(1, 1, 1, 1),))
    assert adds_the_same(Formula("SUM(A1:A1)"), total)
    assert not adds_the_same(Formula("SUM(A1:A2)"), total)
    assert not adds_the_same(Formula("SUBTOTAL(9,A1)"), total)
    assert not adds_the_same(None, total)
