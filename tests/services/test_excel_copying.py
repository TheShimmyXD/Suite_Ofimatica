"""Las fórmulas tras copiar y trasponer, contra lo que dejó Excel (excel_copying.json)."""

from __future__ import annotations

import json
import re
from functools import cache

import pytest

from domain.formulas.translate import Turn, copy_formula, turn_formula
from domain.sheets.editing import own_formula
from domain.sheets.references import MAX_ROW, Area, column_letters, parse_cell
from paths import FIXTURES_DIR
from services.ooxml.package import read_package
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.workbook_reader import (
    read_defined_names,
    read_shared_strings,
    read_workbook_info,
)
from tests.fixtures.excel_copying import BANK, BOOKS

BANKED = json.loads(BANK.read_text("utf-8"))
Formulas = dict[tuple[str, int, int], str]
# Una sola copia de fórmulas normales.
RX_COPY = re.compile(r"(\S+) > (\S+?)(?: > (formulas|trasponer|formulas trasponer))?")
RX_WHOLE = re.compile(r"[A-Z]+:[A-Z]+|\d+:\d+")


@cache
def book(name: str) -> tuple[Formulas, dict[str, str]]:
    """Las fórmulas de un fixture, y las de sus nombres."""
    package = read_package((FIXTURES_DIR / f"{name}.xlsx").read_bytes())
    info, (strings, _) = read_workbook_info(package), read_shared_strings(package)
    found = {}
    for item in info.sheets:
        sheet = read_sheet(package.parts[item.part].data, strings)
        for row, cells in sheet.rows.items():
            for column in cells:
                if formula := own_formula(sheet, row, column):
                    found[item.name, row, column] = formula.text
    return found, {item.name: item.text for item in read_defined_names(package)}


def place(text: str) -> tuple[str, Area]:
    sheet, _, area = text.rpartition("!")
    if RX_WHOLE.fullmatch(area):
        first, last = area.split(":")
        area = f"{first}1:{last}{MAX_ROW}" if first.isalpha() else f"A{first}:XFD{last}"
    return sheet or "Hoja1", Area.parse(area)


def in_excel(case: dict[str, str | None]) -> Formulas:
    """Las fórmulas que cambiaron en ese caso; None donde ya no hay una."""
    found = {}
    for key, text in case.items():
        if match := re.fullmatch(r"(Hoja\d) ([A-Z]+\d+)", key):
            formula = re.match(r"=(.*?)(?: \{.*\})? \[", text or "", re.DOTALL)
            found[match[1], *parse_cell(match[2])] = formula[1] if formula else None
    return found


def cases(rx: re.Pattern[str]) -> list[tuple[str, str]]:
    return [
        (name, case)
        for name in ("copying", "table", "structure")
        for case in BOOKS[name]
        if rx.fullmatch(case) and "error" not in BANKED[name][case]
    ]


@pytest.mark.parametrize(("name", "case"), cases(RX_COPY))
def test_copied_formula_is_as_in_excel(name: str, case: str) -> None:
    source_text, target_text, kind = RX_COPY.fullmatch(case).groups()
    (sheet, source), (other, target) = place(source_text), place(target_text)
    if case in ("G5 > G2", "B3:D8 > J3"):
        pytest.skip("Excel no pega un error en una combinada; una tabla entera se copia como tabla")
    if target_text == "H3":
        # Dentro de una combinada se pega desde su primera celda.
        target = Area(2, 7, 2, 7)
    formulas, _ = book(name)
    turns = "trasponer" in (kind or "")
    height, width = source.bottom - source.top + 1, source.right - source.left + 1
    checked = 0
    for (where, row, column), text in in_excel(BANKED[name][case]).items():
        if where != other or text is None:
            continue
        down, right = (row - target.top), (column - target.left)
        down, right = (right % height, down % width) if turns else (down % height, right % width)
        spot = source.top + down, source.left + right
        turn = Turn(source, row - right, column - down)
        rows, columns = row - spot[0], column - spot[1]
        old = formulas[sheet, *spot]
        new = turn_formula(old, turn) if turns else copy_formula(old, rows, columns)
        assert plain(new) == plain(text), f"{column_letters(column)}{row}: {old}"
        checked += 1
    # En D4 > D5 lo pegado ya estaba igual, y el banco solo dice lo que cambia.
    assert (
        checked
        or case == "D4 > D5"
        or not any(
            where == sheet and source.overlaps(Area(row, column, row, column))
            for where, row, column in formulas
        )
    )


def plain(text: str) -> str:
    """Excel quita las comillas que sobran, y B3:B3 es B3."""
    text = re.sub(r"'(Hoja\d)'!", r"\1!", text)
    return re.sub(r"(\$?[A-Z]+\$?\d+):\1(?!\d)", r"\1", text)
