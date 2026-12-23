"""Cómo se parten las reglas y las validaciones al cortar. Los casos vienen de Excel."""

from __future__ import annotations

import pytest

from domain.formulas.cutting import Cut
from domain.formulas.cutting_rules import clears_target, cut_rule, joined
from domain.sheets.references import MAX_ROW, Area


def cut_of(source: str, target: str, other: str = "Hoja1") -> Cut:
    corner = Area.parse(target)
    return Cut(Area.parse(source), "Hoja1", corner.top, corner.left, other)


def written(parts: list) -> dict[str, list[str]]:
    return {" ".join(map(str, part.areas)): part.formulas for part in parts}


@pytest.mark.parametrize(
    ("source", "target", "wanted"),
    [
        ("B3", "J3", {"A2 A4:A5": ["$B2>50"], "A3": ["$J3>50"]}),
        ("A5", "A3", {"A2 A4": ["$B2>50"], "A3": ["$B5>50"]}),
        ("A5:B5", "A8", {"A2:A4 A8": ["$B2>50"]}),
        ("A2:A5", "B2", {"B2:B5": ["#REF!>50"]}),
        ("J1", "J9", {"A2:A5": ["$B2>50"]}),
        ("A2", "J2", {"A3:A5 J2": ["$B2>50"]}),
    ],
)
def test_a_rule_is_split_where_its_formula_changes(source: str, target: str, wanted: dict) -> None:
    found = cut_rule(
        [Area.parse("A2:A5")], ["$B2>50"], cut_of(source, target), "Hoja1", clears=True
    )
    assert written(found.kept) == wanted
    assert not found.moved


def test_a_rule_goes_to_another_sheet_as_if_copied() -> None:
    cut = cut_of("A2:A3", "F5", "Hoja2")
    found = cut_rule([Area.parse("A2:A5")], ["$B2>50"], cut, "Hoja1", clears=True)
    assert written(found.kept) == {"A4:A5": ["$B4>50"]}
    assert written(found.moved) == {"F5:F6": ["$B5>50"]}


def test_a_validation_follows_the_first_cell_of_each_area() -> None:
    areas = [Area.parse("C4:C9"), Area.parse("C17")]
    found = cut_rule(areas, ["B4>$B$5"], cut_of("B4", "J20"), "Hoja1", clears=True, splits=False)
    assert written(found.kept) == {"C4:C9": ["J20>$B$5"], "C17": ["B17>$B$5"]}


def test_what_another_sheet_covers_keeps_its_formula() -> None:
    cut = Cut(Area.parse("J1:J2"), "Hoja2", 2, 1, "Hoja1")
    found = cut_rule([Area.parse("B2:B3")], ["A2"], cut, "Hoja1", clears=False, splits=False)
    assert written(found.kept) == {"B2:B3": ["A2"]}


def test_a_whole_column_rule_is_not_walked_cell_by_cell() -> None:
    area = Area(1, 1, MAX_ROW, 1)
    found = cut_rule([area], ["$B1>50"], cut_of("A5", "J5"), "Hoja1", clears=True)
    assert written(found.kept) == {f"A1:A4 A6:A{MAX_ROW} J5": ["$B1>50"]}


@pytest.mark.parametrize(
    ("cut", "areas", "clears"),
    [
        (cut_of("J1", "A3"), ["A2:A5"], False),
        (cut_of("A5", "A3"), ["A2:A5"], True),
        (cut_of("J1:K1", "A3"), ["A2:A5"], True),
        (cut_of("J1:K1", "A3", "Hoja2"), [], False),
        (cut_of("J1", "A3", "Hoja2"), ["A2:A5"], True),
    ],
)
def test_when_the_rules_of_the_target_go_away(cut: Cut, areas: list[str], clears: bool) -> None:
    assert clears_target(cut, [Area.parse(area) for area in areas]) is clears


def test_a_covered_rule_goes_away_even_under_one_cell() -> None:
    found = cut_rule([Area.parse("B6")], [], cut_of("J1", "B6"), "Hoja1", clears=False)
    assert not found.kept


def test_joined_areas_are_the_fewest() -> None:
    pieces = [Area.parse(text) for text in ("A1", "B1", "A2", "B2", "D1:D2")]
    assert [str(area) for area in joined(pieces)] == ["A1:B2", "D1:D2"]
