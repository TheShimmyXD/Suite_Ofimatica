"""Qué deja filtrar en el libro abierto, contra Excel (excel_sorting.json)."""

from __future__ import annotations

import json
import re
from datetime import date
from functools import cache
from pathlib import Path

import pytest

from app.sorting import SortOrder
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Formula
from domain.sheets.editing import EditError
from domain.sheets.filtering import (
    AverageSide,
    ChosenValues,
    ColumnFilter,
    Comparison,
    Condition,
    Conditions,
    MonthsOfYear,
    TopItems,
    typed_condition,
)
from domain.sheets.history import Change
from domain.sheets.references import MAX_ROW, Area, parse_cell
from domain.sheets.sorting import SortKey
from domain.sheets.text_match import has_wildcards
from paths import FIXTURES_DIR
from tests.fixtures.excel_sorting import (
    BANK,
    DATE_FILTERS,
    FILTERS,
    TABLE_FILTERS,
    sorting_summary,
    with_filter,
)

BANKED = json.loads(BANK.read_text("utf-8"))
TODAY = date(2026, 12, 24)
RX_FILTER = re.compile(r"(\S+) filtra (\d+)(?: (.*))?")
RX_WRITE = re.compile(r"([A-Z]+\d+) = (.+)")
RX_CONDITION = re.compile(r"(<>|>=|<=|=|>|<)?(.*)")
SIGNS = {
    "<>": Comparison.NOT_EQUAL,
    ">=": Comparison.GREATER_OR_EQUAL,
    "<=": Comparison.LESS_OR_EQUAL,
    ">": Comparison.GREATER,
    "<": Comparison.LESS,
}
# Los filtros de fecha de Excel, por su número.
DYNAMIC = {
    "33": AverageSide(True),
    "34": AverageSide(False),
    "17": MonthsOfYear(1, 3),
    "21": MonthsOfYear(1, 1),
    "25": MonthsOfYear(5, 5),
}
TOPS = {
    "primeros": (True, False),
    "últimos": (False, False),
    "primeros%": (True, True),
    "últimos%": (False, True),
}


def condition(text: str) -> Condition:
    sign, rest = RX_CONDITION.fullmatch(text).groups()
    return typed_condition(SIGNS.get(sign, Comparison.EQUAL), rest, TODAY)


def rule_of(text: str | None) -> ColumnFilter | None:
    """La regla que nombra un caso, como la pide el juez a Excel."""
    if text is None:
        return None
    word, _, rest = text.partition(" ")
    if word == "valores":
        values = rest.split("|")
        if any(map(has_wildcards, values)):
            return Conditions(tuple(map(condition, values)))
        return ChosenValues(tuple(v for v in values if v != "="), "=" in values)
    if word in TOPS:
        return TopItems(float(rest), *TOPS[word])
    if word == "dinámico":
        return DYNAMIC[rest]
    for join in (" y ", " o "):
        if join in text:
            return Conditions(tuple(map(condition, text.split(join))), join == " y ")
    return Conditions((condition(text),))


def cells_of(text: str) -> Area:
    if text[-1].isalpha():
        first, last = text.split(":")
        return Area.parse(f"{first}1:{last}{MAX_ROW}")
    return Area.parse(text)


def do(book: OpenWorkbook, step: str) -> Change:
    book.recalculate()
    if match := RX_FILTER.fullmatch(step):
        area = cells_of(match[1])
        # Con un filtro ya puesto, Excel cuenta la columna desde la primera de ese.
        saved = book.filter_at(0, area).saved
        first = saved.area.left if saved else area.left
        return book.filter_column(0, area, first + int(match[2]) - 1, rule_of(match[3]))
    if step.endswith(" pone filtro"):
        return book.toggle_filter(0, cells_of(step.split()[0]))
    if match := RX_WRITE.fullmatch(step):
        text = match[2]
        content = Formula(text[1:]) if text[0] == "=" else float(text) if text.isdigit() else text
        return book.change_cells(0, {parse_cell(match[1]): (content, None)})
    if step == "A1:G9 ordena A":
        return book.sort_rows(0, SortOrder(Area.parse("A1:G9"), [SortKey(1)], has_heading=True))
    spot = Area.parse("C5" if "tabla" in step else "A1")
    if step in ("quita filtro", "tabla sin flechas"):
        return book.toggle_filter(0, spot)
    if step in ("quita condiciones", "tabla sin condiciones"):
        return book.clear_filters(0, spot)
    assert step in ("vuelve a aplicar", "tabla vuelve")
    return book.reapply_filter(0, spot)


def summary(book: OpenWorkbook) -> dict[str, str]:
    found = sorting_summary(book.current_package())
    return {key: text for key, text in found.items() if text != " []"}


@cache
def untouched(name: str) -> dict[str, str]:
    return summary(open_workbook(FIXTURES_DIR / name))


def same(found: dict[str, str | None]) -> dict[str, object]:
    """Sin el identificador que inventa Excel, y sin el orden en que quedan los valores marcados."""
    clean = {}
    for key, text in found.items():
        if text is None or key == "elegido":
            continue
        text = re.sub(r" uid=\S+?}|_xludf\.", "", text)
        clean[key] = sorted(re.split(r"(?=<)", text)) if key.endswith("autoFilter") else text
    return clean


def check(name: str, case: str, banked: dict[str, str]) -> None:
    book = open_workbook(FIXTURES_DIR / name)
    *steps, last = case.split(" ;; ")
    for step in steps:
        do(book, step)
    before = summary(book)
    if "error" in banked:
        with pytest.raises(EditError):
            do(book, last)
        assert summary(book) == before
        return
    change = do(book, last)
    after = summary(book)
    assert same(after) == same({**untouched(name), **banked})
    book.put_back(0, change.before)
    assert summary(book) == before
    book.put_back(0, change.after)
    assert summary(book) == after


@pytest.mark.parametrize("case", FILTERS)
def test_filtered_book_is_as_in_excel(case: str) -> None:
    check("sorting.xlsx", case, BANKED["filters"][case])


@pytest.mark.parametrize("case", TABLE_FILTERS)
def test_filtered_table_is_as_in_excel(case: str) -> None:
    check("table.xlsx", case, BANKED["table_filters"][case])


@pytest.mark.parametrize("name", DATE_FILTERS)
def test_saved_dates_are_applied_as_in_excel(name: str, tmp_path: Path) -> None:
    path = tmp_path / "fechas.xlsx"
    path.write_bytes(with_filter(*DATE_FILTERS[name]).to_bytes())
    book = open_workbook(path)
    book.recalculate()
    spot = Area.parse("J1" if name == "número sin formato" else "A1")
    book.reapply_filter(0, spot)
    hidden = [row for row in range(2, 33) if book.sheet(0).is_row_hidden(row)]
    wanted = BANKED["date_filters"][name]
    # La fila 6 ya venía oculta, y con el filtro de J1:J12 también.
    assert hidden == wanted
