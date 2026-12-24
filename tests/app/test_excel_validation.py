"""Lo que admite la suite es lo que admite Excel: tests/fixtures/excel_validation.json."""

from __future__ import annotations

import json
from functools import cache

import pytest

from app.validation import RefusedEntry, ValidationBook
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.references import column_letters
from paths import FIXTURES_DIR
from tests.fixtures.validated_book import CHECKS, VALUES

BANK = json.loads((FIXTURES_DIR.parent / "excel_validation.json").read_text(encoding="utf-8"))
# Al teclear 5 en "abc, 5 ,ABC" Excel lo admite (caso B21 de teclas); Validation.Value dice que no.
KNOWN = {(53, row) for row in (1, 7, 24, 26)}


@cache
def opened() -> tuple[OpenWorkbook, ValidationBook]:
    book = open_workbook(FIXTURES_DIR / "validated.xlsx")
    book.recalculate()
    return book, ValidationBook()


def is_admitted(row: int, column: int) -> bool:
    book, rules = opened()
    try:
        rules.check(book, 0, (row, column))
    except RefusedEntry:
        return False
    return True


@pytest.mark.parametrize("number", range(1, len(CHECKS) + 1))
def test_a_rule_admits_the_same_values_as_excel(number):
    excel = BANK["valores"][column_letters(number)]
    wrong = [
        VALUES[row - 1]
        for row in range(1, len(VALUES) + 1)
        if is_admitted(row, number) != (excel[row - 1] == "1") and (number, row) not in KNOWN
    ]
    assert wrong == []


LISTS = {
    spot: seen[0]
    for sheet, spot, steps, seen, _ in BANK["listas"]
    if steps == ["%{DOWN}"] and spot != "A2"
}


@pytest.mark.parametrize("spot", LISTS)
def test_a_list_offers_the_same_items_as_excel(spot):
    book, rules = opened()
    place = ord(spot[0]) - 64
    found = rules.choices(book, 2, (int(spot[1:]), place))
    view = rules.cell_view(book, 2, (int(spot[1:]), place))
    seen = LISTS[spot]
    if seen is None:
        # Sin flecha, o con una fórmula que no lleva a ninguna celda.
        assert found.items == [] or view is None
    else:
        assert view.has_list
        assert (found.items, found.picked) == (seen["list"], seen["chosen"])
