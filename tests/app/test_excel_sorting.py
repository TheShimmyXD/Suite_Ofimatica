"""Qué deja ordenar en el libro abierto, contra Excel (excel_sorting.json)."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from functools import cache
from pathlib import Path

import pytest

from app.sorting import SortOrder
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Cell, Formula, FormulaKind
from domain.sheets.editing import EditError
from domain.sheets.history import Change
from domain.sheets.references import Area, column_number, parse_cell
from domain.sheets.sorting import SortKey
from paths import FIXTURES_DIR
from services.ooxml.package import read_package
from tests.fixtures.excel_sorting import BANK, SORTS, sorting_summary

BOOK = FIXTURES_DIR / "sorting.xlsx"
BANKED = json.loads(BANK.read_text("utf-8"))["sorts"]
SHEET, WORKBOOK = "xl/worksheets/sheet1.xml", "xl/workbook.xml"
RX_SORT = re.compile(r"(\S+) ordena (.+?)( sin encabezado)?( con mayúsculas)?")
RX_BUTTON = re.compile(r"(\S+) botón (asc|desc)")
RX_FILTER = re.compile(r"(\S+) filtra (\d+) (.+)")
RX_WRITE = re.compile(r"([A-Z]+\d+)(?::[A-Z]+\d+)? = (.+)")
RX_HIDDEN = re.compile(r"Hoja1 fila (\d+)")
FILTERS = {
    ">15": '<customFilters><customFilter operator="greaterThan" val="15"/></customFilters>',
    "*": '<customFilters><customFilter val="*"/></customFilters>',
}
# A una suma que se teclea, Excel le pone el formato de lo que suma: el de B4.
FORMATTED = {"H5 = =SUM(B4:B6)+C5": (4, 2)}
CASES = [case for case in SORTS if not case.endswith("de lado")]


def cells_of(text: str) -> Area:
    if text[0].isdigit():
        top, bottom = text.split(":")
        return Area.parse(f"A{top}:XFD{bottom}")
    first, _, last = text.partition(":")
    return Area.parse(text if first[-1].isdigit() else f"{first}1:{last}1048576")


def filtered_book(folder: Path, area: str, column: str, rule: str, hidden: list[int]) -> Path:
    """El libro con ese filtro ya puesto y esas filas escondidas, como lo deja Excel."""
    package = read_package(BOOK.read_bytes())
    part, workbook = package.parts[SHEET], package.parts[WORKBOOK]
    text = part.data.decode()
    for row in hidden:
        assert f'<row r="{row}"' in text
        text = text.replace(f'<row r="{row}"', f'<row r="{row}" hidden="1"')
    found = f'<filterColumn colId="{int(column) - 1}">{FILTERS[rule]}</filterColumn>'
    text = text.replace(
        "</sheetData>", f'</sheetData><autoFilter ref="{area}">{found}</autoFilter>'
    )
    package.parts[SHEET] = replace(part, data=text.encode())
    place = re.sub(r"([A-Z]+)(\d+)", r"$\1$\2", area)
    name = f'<definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">Hoja1!{place}</definedName>'
    names = workbook.data.decode().replace("</definedNames>", f"{name}</definedNames>")
    package.parts[WORKBOOK] = replace(workbook, data=names.encode())
    target = folder / "filtrado.xlsx"
    target.write_bytes(package.to_bytes())
    return target


def opened(folder: Path, case: str) -> OpenWorkbook:
    first, _, _ = case.partition(" ;; ")
    if (match := RX_FILTER.fullmatch(first)) is None:
        return open_workbook(BOOK)
    hidden = [int(found[1]) for key in BANKED[case] if (found := RX_HIDDEN.fullmatch(key))]
    return open_workbook(filtered_book(folder, *match.groups(), hidden))


def do(book: OpenWorkbook, step: str) -> Change | None:
    book.recalculate()
    if match := RX_BUTTON.fullmatch(step):
        area = cells_of(match[1])
        active = area.top, area.left
        # Una combinada se elige entera.
        area = next((one for one in book.sheet(0).merged if one.overlaps(area)), area)
        return book.sort_by_cell(0, area, active, descends=match[2] == "desc")
    if match := RX_SORT.fullmatch(step):
        in_filter = match[1] == "filtro"
        keys = [SortKey(column_number(k.split()[0]), " " in k) for k in match[2].split(",")]
        area = cells_of("A1:G9" if in_filter else match[1])
        order = SortOrder(area, keys, not match[3], bool(match[4]), in_filter)
        return book.sort_rows(0, order)
    if match := RX_WRITE.fullmatch(step):
        spot, text = parse_cell(match[1]), match[2]
        if text.startswith("{"):
            area = Area.parse(step.partition(" = ")[0])
            formula = Formula(text[1:-1], FormulaKind.ARRAY, area)
            if area == Area(*spot, *spot):
                book.change_cells(0, {spot: (formula, None)})
            else:
                # La suite todavía no las escribe: va como si el libro la trajera.
                book.sheet(0).rows[spot[0]][spot[1]] = Cell(None, formula)
        elif text.startswith("="):
            style = FORMATTED.get(step) and book.sheet(0).style_at(*FORMATTED[step])
            book.change_cells(0, {spot: (Formula(text[1:]), style)})
        else:
            book.change_cells(0, {spot: (float(text) if text.isdigit() else text, None)})
    return None


def summary(book: OpenWorkbook) -> dict[str, str]:
    """Sin las celdas vacías y sin formato: Excel no las guarda, y no dicen nada."""
    found = sorting_summary(book.current_package())
    return {key: text for key, text in found.items() if text != " []"}


@cache
def untouched() -> dict[str, str]:
    return summary(open_workbook(BOOK))


def expected(banked: dict[str, str | None]) -> dict[str, str]:
    known = {key: text for key, text in banked.items() if key != "elegido"}
    found = {**untouched(), **known}
    # El identificador lo inventa Excel; la suite deja el que haya. Y _xludf es de cómo se escribió.
    return {
        key: re.sub(r" uid=\S+?}|_xludf\.", "", text)
        for key, text in found.items()
        if text is not None
    }


@pytest.mark.parametrize("case", CASES)
def test_sorted_book_is_as_in_excel(case: str, tmp_path: Path) -> None:
    book, banked = opened(tmp_path, case), BANKED[case]
    *steps, last = case.split(" ;; ")
    for step in steps:
        do(book, step)
    before = summary(book)
    if "error" in banked or len(banked) < 2:
        with pytest.raises(EditError):
            do(book, last)
        assert summary(book) == before
        return
    change = do(book, last)
    after = summary(book)
    assert after == expected(banked)
    book.put_back(0, change.before)
    assert summary(book) == before
    book.put_back(0, change.after)
    assert summary(book) == after
