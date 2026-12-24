"""Lo que admite la suite es lo que admite Excel: tests/fixtures/excel_validation.json."""

from __future__ import annotations

import json
import re
from functools import cache

import pytest

from app.desk import WorkbookDesk
from app.validation import RefusedEntry, ValidationBook
from app.validation_desk import ValidationDesk
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.references import Area, column_letters
from paths import FIXTURES_DIR
from tests.app.test_desk_editing import desk_for, shown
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


# Lo que SendKeys escribe distinto, y los pasos que solo teclean y dan Enter.
PLAIN = {"{+}": "+", "{%}": "%"}
# "Hay referencias circulares" es otro aviso, y la suite lo da por su cuenta.
TYPED = {
    f"{spot} {steps[0]}": (spot, steps[0], seen[0], left)
    for _, spot, steps, seen, left in BANK["teclas"]
    if len(steps) == 1 and re.fullmatch(r"([^{^%~]|\{[+%]\})+~", steps[0]) and steps[0] != "=B2~"
}
# Enter escribe lo marcado en la lista que se abre al teclear: lo prueba AppValidation.test.tsx.
for offered in ("B11 UNO~", "B21 Abc~", "B20 ABC~"):
    del TYPED[offered]
SEVERITIES = {"&Reintentar": "stop", "&No": "warning", "Aceptar": "information"}


def place_of(spot: str) -> tuple[int, int]:
    area = Area.parse(spot)
    return area.top, area.left


@pytest.fixture
def desk(tmp_path) -> WorkbookDesk:
    return desk_for("validated.xlsx", tmp_path)


@pytest.mark.parametrize("case", TYPED)
def test_typing_is_answered_as_in_excel(desk, case):
    spot, keys, alert, left = TYPED[case]
    text = keys.removesuffix("~")
    for sent, meant in PLAIN.items():
        text = text.replace(sent, meant)
    written = ValidationDesk(desk).write(1, place_of(spot), text)
    if alert is None:
        assert written.alert is None and shown(desk, spot, 1) == left["text"]
        return
    texts = [text for kind, text in alert["parts"] if kind == "Static" and text]
    title = alert["title"].replace("Microsoft Excel", "Suite Ofimática")
    assert written.alert.severity == SEVERITIES[alert["focus"]]
    assert (written.alert.title, written.alert.text) == (title, texts[0].replace("\r", "\n"))


# Cada elemento que se eligió con Enter, y cómo quedó su celda.
PICKED = {
    f"{spot} {' '.join(steps)}": (spot, seen[-2]["list"][seen[-2]["chosen"]], left)
    for _, spot, steps, seen, left in BANK["listas"]
    if len(steps) > 1 and steps[-1] in ("~", "{TAB}") and seen[-2]
}


@pytest.mark.parametrize("case", PICKED)
def test_what_is_picked_is_left_as_in_excel(desk, case):
    spot, item, left = PICKED[case]
    ValidationDesk(desk).pick(2, place_of(spot), item)
    assert shown(desk, spot, 2) == left["text"]
