"""El reparto en páginas de printing.xlsx contra el PDF que hace Excel (juez/impresion.py)."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from domain.printing.header_text import HeaderParts, PageFacts, header_parts, texts_of
from domain.printing.paging import Layout, Page, lay_out
from domain.printing.print_area import printed_lines, used_to_print
from domain.printing.printer_metrics import printer_metrics
from domain.sheets.fonts import measure
from paths import FIXTURES_DIR
from services.ooxml.package import read_package
from services.ooxml.page_reader import read_page_setup
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.workbook_reader import read_workbook_info
from tests.fixtures.printed_book import SHEETS, is_labeled

BANK = FIXTURES_DIR.parent / "excel_pages.json"
EXCEL = json.loads(BANK.read_text(encoding="utf-8"))["sheets"]
PACKAGE = read_package((FIXTURES_DIR / "printing.xlsx").read_bytes())
INFO = read_workbook_info(PACKAGE)
# El texto de una celda empieza estos puntos a la derecha de su borde, al 100 %.
PADDING = 12
# La impresora de la VM es de papel carta: Excel corta un A4 como A4 y después lo encoge. Y sin
# márgenes empieza 8 puntos más allá.
MOVED = {"a4", "no_margins"}


def layout_of(name: str) -> Layout:
    index = list(SHEETS).index(name)
    part = INFO.sheets[index].part
    sheet = read_sheet(PACKAGE.parts[part].data, [])
    setup = read_page_setup(PACKAGE, part, index)
    normal = INFO.normal_font
    used = used_to_print(sheet, INFO.styles)
    lines = printed_lines(sheet, setup, used, measure(normal), printer_metrics(normal))
    return lay_out(setup, lines)


def labels(name: str, page: Page) -> set[tuple[int, int]]:
    """Las celdas con texto que deben ir en esa página."""
    sheet = SHEETS[name]
    if sheet.cells:
        spot = (10, 4) if name == "used_far" else (1, 1)
        return {spot} if _is_in(page, *spot) else set()
    return {
        (row, column)
        for row in page.rows.lines
        for column in page.columns.lines
        if row <= sheet.rows and column <= sheet.columns and is_labeled(row, column)
    }


def _is_in(page: Page, row: int, column: int) -> bool:
    return row in page.rows.lines and column in page.columns.lines


def numbers(text: str | None) -> set[int]:
    found: set[int] = set()
    for part in (text or "").split(","):
        if part:
            first, _, last = part.partition("-")
            found |= set(range(int(first), int(last or first) + 1))
    return found


@pytest.mark.parametrize("name", SHEETS)
def test_pages_are_cut_where_excel_cuts(name):
    layout = layout_of(name)
    assert len(layout.pages) == len(EXCEL[name])
    for page, seen in zip(layout.pages, EXCEL[name], strict=True):
        found = labels(name, page)
        assert {row for row, _ in found} == numbers(seen.get("rows"))
        assert {column for _, column in found} == numbers(seen.get("columns"))


@pytest.mark.parametrize("name", [name for name in SHEETS if name not in MOVED])
def test_cells_start_where_excel_puts_them(name):
    layout = layout_of(name)
    for page, seen in zip(layout.pages, EXCEL[name], strict=True):
        if "first" not in seen:
            continue
        row, column = min(labels(name, page))
        left = page.left + sum(page.columns.sizes[: page.columns.lines.index(column)])
        assert abs(left + PADDING * layout.scale / 100 - seen["first"][0]) <= 1.5


def words(parts: HeaderParts) -> list[str]:
    return [
        run.text
        for side in (parts.left, parts.center, parts.right)
        for line in side
        for run in line
    ]


@pytest.mark.parametrize("name", [name for name in SHEETS if name.startswith("header")])
def test_headers_say_what_excel_prints(name):
    index = list(SHEETS).index(name)
    setup = read_page_setup(PACKAGE, INFO.sheets[index].part, index).header_footer
    for position, seen in enumerate(EXCEL[name]):
        facts = PageFacts(position + 1, len(EXCEL[name]), datetime(2026, 1, 2), name, "", "")
        header, footer = (
            header_parts(text, facts) for text in texts_of(setup, position, position + 1)
        )
        assert words(header) + words(footer) == [text for text, *_ in seen["texts"]]
