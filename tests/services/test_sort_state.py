"""Dónde queda anotado en el archivo el orden de una lista."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from domain.sheets.references import Area
from paths import FIXTURES_DIR
from services.ooxml.package import Package, read_package
from services.ooxml.structure.sort_state import SavedSort, filter_area, with_sort

SHEET = "xl/worksheets/sheet1.xml"
SAVED = SavedSort(Area.parse("A2:G9"), [(Area.parse("B1:B9"), True), (Area.parse("A1:A9"), False)])
WRITTEN = (
    '<sortState ref="A2:G9"><sortCondition descending="1" ref="B1:B9"/>'
    '<sortCondition ref="A1:A9"/></sortState>'
)
OLD = '<sortState ref="A2:A3"><sortCondition ref="A2:A3"/></sortState>'


def book_with(extra: str) -> Package:
    package = read_package((FIXTURES_DIR / "sorting.xlsx").read_bytes())
    part = package.parts[SHEET]
    data = part.data.replace(b"</sheetData>", b"</sheetData>" + extra.encode())
    return Package({**package.parts, SHEET: replace(part, data=data)})


def after_cells(package: Package) -> str:
    return package.parts[SHEET].data.decode().partition("</sheetData>")[2]


@pytest.mark.parametrize("old", ["", OLD])
def test_the_new_order_replaces_the_old_one(old):
    package = book_with(old)
    before = package.parts[SHEET].data
    found = after_cells(with_sort(package, SHEET, SAVED))
    assert found == WRITTEN + after_cells(book_with(""))
    assert package.parts[SHEET].data == before


def test_a_filter_keeps_its_own_order_apart():
    filtered = f'<autoFilter ref="A1:G9">{OLD}<extLst/></autoFilter>'
    package = book_with(filtered)
    inside = after_cells(with_sort(package, SHEET, SAVED, in_filter=True))
    assert inside.startswith(f'<autoFilter ref="A1:G9">{WRITTEN}<extLst/></autoFilter><mergeCells')
    beside = after_cells(with_sort(package, SHEET, SAVED))
    assert beside.startswith(f"{filtered}{WRITTEN}<mergeCells")


def test_letter_case_is_noted_only_when_it_counts():
    found = after_cells(with_sort(book_with(""), SHEET, replace(SAVED, exact=True)))
    assert re.match(r'<sortState caseSensitive="1" ref="A2:G9">', found)


@pytest.mark.parametrize(
    ("extra", "area"), [("", None), ('<autoFilter ref="A20:B22"/>', "A20:B22"), ("<autoFilter/>", None)]
)  # fmt: skip
def test_finds_where_the_filter_is(extra, area):
    assert filter_area(book_with(extra), SHEET) == (area and Area.parse(area))
