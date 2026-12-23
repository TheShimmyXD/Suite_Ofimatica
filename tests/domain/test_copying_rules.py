"""Dónde quedan las reglas al pegar encima; lo medido en Excel está en test_excel_pasted_rules."""

from __future__ import annotations

import pytest

from domain.formulas.copying_rules import extends, uncovered
from domain.sheets.references import Area


def areas(text: str) -> list[Area]:
    return [Area.parse(one) for one in text.split()]


def spots(found: list[Area]) -> list[tuple[int, int]]:
    return sorted(
        (row, column)
        for area in found
        for row in range(area.top, area.bottom + 1)
        for column in range(area.left, area.right + 1)
    )


@pytest.mark.parametrize("box", ["C3", "B2:C3", "D4:F6", "A1:B9", "C1:C9", "A3:F3", "A1:F9", "H1"])
def test_uncovered_is_every_other_cell_once(box: str) -> None:
    old, covered = areas("B2:D4 B6:D7"), areas(box)
    gone = set(spots(covered))
    assert spots(uncovered(old, covered)) == [spot for spot in spots(old) if spot not in gone]


@pytest.mark.parametrize(
    ("pasted", "is_longer"),
    [("A6", True), ("A1", True), ("A5:A8", True), ("A3", True), ("A7", False), ("B2:B5", False)],
)
def test_rule_grows_only_up_and_down(pasted: str, is_longer: bool) -> None:
    assert extends(areas("A2:A5"), areas(pasted)) is is_longer
