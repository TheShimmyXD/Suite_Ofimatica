"""La lista de valores de un filtro, igual a la que muestra Excel."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.line_sizes import LineSize
from app.workbooks import open_workbook
from domain.sheets.filter_values import ColumnKind, FilterValues
from domain.sheets.filtering import (
    ChosenValues,
    ColumnFilter,
    Comparison,
    Condition,
    Conditions,
    TopItems,
)
from domain.sheets.references import MAX_COLUMN, Area
from tests.fixtures.excel_filter_lists import BANK, CASES, KINDS, book_bytes

SEEN = json.loads(BANK.read_text("utf-8"))
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto")
MONTHS += ("septiembre", "octubre", "noviembre", "diciembre")
CHECKED, SOME, UNCHECKED = 1, 2, 3
ORDERS = {"=": Comparison.EQUAL, "<>": Comparison.NOT_EQUAL, ">": Comparison.GREATER}
# Operadores de Range.AutoFilter.
AND, TOP, IN_LIST = 1, 3, 7
HEADING = Area(1, 1, 1, 1)


def rows_of(found: FilterValues) -> list[list]:
    """La lista como la muestra Excel: a qué profundidad va cada renglón, su texto y su marca."""
    rows: list[tuple[int, str, list[bool]]] = []
    levels: dict[tuple[int, ...], list[bool]] = {}
    for date in found.dates:
        for depth in range(len(date.parts)):
            prefix = date.parts[: depth + 1]
            if prefix not in levels:
                levels[prefix] = []
                rows.append((depth, _part(depth, date.parts[depth]), levels[prefix]))
            levels[prefix].append(date.is_marked)
    rows += [(0, item.text, [item.is_marked]) for item in found.texts]
    if found.blanks is not None:
        rows.append((0, "(Vacías)", [found.blanks]))
    whole = [mark for depth, _, marks in rows for mark in marks if depth == 0]
    return [[d, t, _mark(m)] for d, t, m in [(0, "(Seleccionar todo)", whole), *rows]]


def _part(depth: int, value: int) -> str:
    if depth == 0:
        return str(value)
    if depth == 1:
        return MONTHS[value - 1]
    return f"{value:02}" if depth < 4 else f":{value:02}"


def _mark(marks: list[bool]) -> int:
    return CHECKED if all(marks) else SOME if any(marks) else UNCHECKED


def rule_of(args: list) -> ColumnFilter:
    """Los argumentos de Range.AutoFilter como el filtro que dejan."""
    first, *more = args
    if more[:1] == [IN_LIST]:
        return ChosenValues(tuple(first))
    if more[:1] == [TOP]:
        return TopItems(float(first))
    tests = []
    for text in (first, *more[1:]):
        sign = next((sign for sign in ("<>", ">", "=") if text.startswith(sign)), "=")
        tests.append(Condition(ORDERS[sign], text.removeprefix(sign)))
    return Conditions(tuple(tests), needs_all=more[:1] == [AND])


def test_an_hour_marks_its_day_if_there_is_no_other():
    """Excel deja a medias el mes y el día aunque no tengan nada más: aquí salen marcados."""
    excel = [row for row in SEEN["una hora"] if row[2] == SOME and row[0]]
    assert [row[1] for row in excel] == ["febrero", "28"]


@pytest.mark.parametrize("name", [name for name in CASES if name != "una hora"])
def test_the_list_is_as_in_excel(name, tmp_path):
    assert rows_of(opened(CASES[name], tmp_path)) == SEEN[name]


@pytest.mark.parametrize("name", KINDS)
def test_the_kind_of_a_column_is_as_in_excel(name, tmp_path):
    kind, case = KINDS[name]
    assert opened(case, tmp_path).kind is ColumnKind(kind)


def opened(case: dict, tmp_path: Path) -> FilterValues:
    """La lista de la flecha de ese caso."""
    path = tmp_path / "lista.xlsx"
    path.write_bytes(book_bytes({"": case}))
    book = open_workbook(path)
    book.recalculate()
    for row in case.get("hidden", []):
        area = Area(row, 1, row, MAX_COLUMN)
        book.resize_lines(0, area, LineSize(hidden=True, of_rows=True))
    for column, args in case.get("filters", []):
        book.filter_column(0, HEADING, column, rule_of(args))
    return book.column_values(0, HEADING, case.get("column", 1)).values
