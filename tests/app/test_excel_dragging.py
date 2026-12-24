"""El controlador de relleno y la brocha, contra lo que deja Excel con ratón (excel_dragging.json).

Hasta qué celda llega cada arrastre es de la ventana: web/src/features/clipboard/filling.test.ts.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from app.pasting import Paste
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Formula, RowFormat
from domain.sheets.editing import EditError
from domain.sheets.filling import FillKind
from domain.sheets.formatting import FormatChange
from domain.sheets.history import Change
from domain.sheets.merging import Merge
from domain.sheets.references import Area, column_letters, parse_cell
from paths import FIXTURES_DIR
from services.ooxml.blank_book import blank_book

BANK = json.loads((FIXTURES_DIR.parent / "excel_dragging.json").read_text("utf-8"))
CASES = [
    (group, name) for group, cases in BANK.items() if isinstance(cases, dict) for name in cases
]
# En qué se aparta la suite a sabiendas (LIMITES).
DIFFERENT = {
    "con filtro, algo debajo": "sin filas a la vista que llenar, Excel copia la de arriba encima",
}
DATES = {"1/30/2026": 46052.0, "1/31/2026": 46053.0}


def opened(start: dict) -> OpenWorkbook:
    """Un libro en blanco con lo que el juez escribió."""
    book = OpenWorkbook(blank_book(datetime(2026, 12, 24)), Path("nuevo.xlsx"))
    contents = {}
    for place, value in start.items():
        style = None
        if value in DATES:
            value, style = DATES[value], book.style_with_format(0, 14)
        elif isinstance(value, str) and value.startswith("="):
            value = Formula(value[1:])
        contents[parse_cell(place)] = value, style
    book.change_cells(0, contents)
    book.recalculate()
    return book


def cells_of(book: OpenWorkbook) -> dict[str, str]:
    found = {}
    for row, column, cell in book.sheet(0).cells_in(Area.parse("A1:J14")):
        if cell.formula is not None:
            text = f"={cell.formula.text}"
        elif cell.value is not None:
            text = str(int(cell.value)) if isinstance(cell.value, float) else str(cell.value)
        else:
            continue
        found[f"{column_letters(column)}{row}"] = text
    return found


def colors_of(book: OpenWorkbook) -> dict[str, int]:
    """Los fondos, con los colores como los cuenta Excel: el rojo va al final."""
    found = {}
    for row, column, cell in book.sheet(0).cells_in(Area.parse("A1:J14")):
        if color := book.info.styles[cell.style].fill.foreground:
            red, green, blue = bytes.fromhex(book.info.palette.css(color).removeprefix("#"))
            found[f"{column_letters(column)}{row}"] = red | green << 8 | blue << 16
    return found


def rule_areas(book: OpenWorkbook, index: int) -> list[Area]:
    return [area for rule in book._content.rules(index).rules for area in rule.areas]


def drag(book: OpenWorkbook, source: Area, kept: Area, is_cleared: bool, with_ctrl: bool) -> Change:
    if kept == source and not is_cleared:
        pytest.skip("el arrastre no salió de lo elegido: no hay cambio")
    if source.contains(kept):
        return book.clear_beyond(0, source, kept)
    return book.fill_cells(0, source, kept, FillKind.OPPOSITE if with_ctrl else FillKind.NORMAL)


@pytest.mark.parametrize(("group", "name"), CASES)
def test_the_handle_leaves_what_excel_leaves(
    group: str, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if name in DIFFERENT:
        pytest.skip(DIFFERENT[name])
    case = BANK[group][name]
    wanted, book = case["after"], opened(case["start"])
    sheet, filters, chosen, change = book.sheet(0), [], None, None
    monkeypatch.setattr("app.pasting.filtered_areas", lambda *_: filters)
    for verb, *rest in case["steps"]:
        area = None if verb in ("double", "drag", "hide") else Area.parse(rest[0])
        if verb == "select":
            chosen = area
        elif verb == "filter":
            filters = [area]
            for row in range(area.top + 1, area.bottom + 1):
                if sheet.cell(row, area.left).value != rest[1]:
                    sheet.row_formats[row] = RowFormat(hidden=True)
        elif verb == "hide":
            first, last = map(int, rest[0].split(":"))
            for row in range(first, last + 1):
                sheet.row_formats[row] = RowFormat(hidden=True)
        elif verb == "color":
            color = rest[1].to_bytes(3, "little").hex().upper()
            book.format_cells(0, area, FormatChange(fill=color))
        elif verb == "brush":
            before = cells_of(book), colors_of(book)
            change = book.paste_cells(0, Area.parse(rest[1]), Paste(0, area, is_brush=True))
        else:
            before = cells_of(book), colors_of(book)
            if verb == "double":
                change = book.fill_below(0, chosen)
            else:
                is_cleared = not any(
                    chosen.contains(Area.parse(place)) for place in wanted["cells"]
                )
                kept = Area.parse(wanted["selection"])
                change = drag(book, chosen, kept, is_cleared, "ctrl" in rest)
    after = cells_of(book), colors_of(book)
    assert after == (wanted["cells"], wanted["colors"])
    if change.is_empty:
        assert wanted["selection"] == str(chosen)
        return
    assert str(change.area) == wanted["selection"]
    book.put_back(0, change.before)
    assert (cells_of(book), colors_of(book)) == before
    book.put_back(0, change.after)
    assert (cells_of(book), colors_of(book)) == after


def test_double_click_ignores_what_the_filter_hides(monkeypatch: pytest.MonkeyPatch) -> None:
    book = opened({f"A{row}": row for row in range(1, 7)} | {"B1": 7, "B3": 9})
    book.sheet(0).row_formats[3] = RowFormat(hidden=True)
    monkeypatch.setattr("app.pasting.filtered_areas", lambda *_: [Area.parse("A1:B6")])
    assert str(book.fill_below(0, Area.parse("B1")).area) == "B1:B6"
    assert cells_of(book)["B3"] == "9"


@pytest.mark.parametrize(
    ("start", "chosen", "reached"),
    [
        # Lo de más arriba une una columna que baja más.
        ({"C4": 7, "C3": 1, "C2": 1, "D1": 1, "E2": 1, "E3": 1, "E4": 1, "E5": 1}, "C4", "C4:C5"),
        # Solo se tocan en la esquina.
        ({"B1": 7, "A2": 1, "A3": 1}, "B1", "B1:B3"),
        ({"A1": 1, "A2": 2, "B4": 5}, "B1", None),
    ],
)
def test_how_far_a_double_click_goes(start: dict, chosen: str, reached: str | None) -> None:
    change = opened(start).fill_below(0, Area.parse(chosen))
    assert (None if change.is_empty else str(change.area)) == reached


def test_an_empty_cell_with_format_is_not_filled() -> None:
    book = opened({"A1": 1, "A2": 2})
    book.format_cells(0, Area.parse("B1"), FormatChange(fill="FF0000"))
    assert book.fill_below(0, Area.parse("B1")).is_empty
    assert colors_of(book) == {"B1": 255}


def test_filling_only_formats_with_a_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    book = opened({"A1": 1, "A3": 5})
    book.format_cells(0, Area.parse("A1"), FormatChange(fill="FF0000"))
    book.sheet(0).row_formats[2] = RowFormat(hidden=True)
    monkeypatch.setattr("app.pasting.filtered_areas", lambda *_: [Area.parse("A1:A3")])
    book.fill_cells(0, Area.parse("A1"), Area.parse("A1:A3"), FillKind.FORMATS)
    assert (cells_of(book), colors_of(book)) == ({"A1": "1", "A3": "5"}, {"A1": 255, "A3": 255})
    book.format_cells(0, Area.parse("A3"), FormatChange(fill="FFFF00"))
    book.fill_cells(0, Area.parse("A1"), Area.parse("A1:A3"), FillKind.NO_FORMATS)
    after = {"A1": "1", "A3": "1"}, {"A1": 255, "A3": 65535}
    assert (cells_of(book), colors_of(book)) == after


def test_filling_to_the_left_with_a_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    book = opened({"D1": "Item 1", "D2": "Item 2", "D3": "Item 3"})
    book.sheet(0).row_formats[2] = RowFormat(hidden=True)
    monkeypatch.setattr("app.pasting.filtered_areas", lambda *_: [Area.parse("D1:D3")])
    book.fill_cells(0, Area.parse("D1:D3"), Area.parse("B1:D3"))
    found = cells_of(book)
    assert [found.get(place) for place in ("B1", "C1", "B2", "B3", "C3")] == [
        "Item 1", "Item 1", None, "Item 3", "Item 3",
    ]  # fmt: skip


def test_the_brush_and_merged_cells() -> None:
    book = opened({"A1": 1})
    book.merge_cells(0, Area.parse("A1:B1"), Merge.MERGE)
    brush = Paste(0, Area.parse("A1:B2"), is_brush=True)
    book.paste_cells(0, Area.parse("D1:E2"), brush)
    book.paste_cells(0, Area.parse("D5:E8"), brush)
    # En una sola columna solo cabe media combinada: no combina nada.
    book.paste_cells(0, Area.parse("J1:J2"), brush)
    merged = [Area.parse(text) for text in ("A1:B1", "D1:E1", "D5:E5", "D7:E7")]
    assert sorted(map(str, book.sheet(0).merged)) == sorted(map(str, merged))
    for target in ("G1:I2", "D1:E3"):
        with pytest.raises(EditError, match="combinadas"):
            book.paste_cells(0, Area.parse(target), brush)


def test_the_brush_carries_the_rules_of_each_piece() -> None:
    book = open_workbook(FIXTURES_DIR / "rules.xlsx")
    index, area = next(
        (index, rule_area)
        for index, info in enumerate(book.info.sheets)
        if info.has_cells
        for rule_area in rule_areas(book, index)
    )
    corner = Area(area.top, area.left, area.top, area.left)
    target = Area(200, 5, 202, 6)
    book.paste_cells(index, target, Paste(index, corner, is_brush=True))
    assert any(target.overlaps(found) for found in rule_areas(book, index))
    column = replace(corner, bottom=corner.top + 1)
    target = Area(300, 5, 302, 5)
    book.paste_cells(index, target, Paste(index, column, is_brush=True))
    assert any(found.contains(Area(302, 5, 302, 5)) for found in rule_areas(book, index))


def test_with_a_filter_there_are_no_series(monkeypatch: pytest.MonkeyPatch) -> None:
    book = opened({"A1": 1})
    monkeypatch.setattr("app.pasting.filtered_areas", lambda *_: [Area.parse("A1:A6")])
    with pytest.raises(EditError, match="filtro"):
        book.fill_cells(0, Area.parse("A1"), Area.parse("A1:A6"), FillKind.SERIES)


@pytest.mark.parametrize("kept", ["A2:B3", "A1:A2", "A1:C3"])
def test_what_stays_is_the_start_of_what_was_chosen(kept: str) -> None:
    book = opened({"A1": 1, "B3": 2})
    with pytest.raises(EditError, match="desde el final"):
        book.clear_beyond(0, Area.parse("A1:B3"), Area.parse(kept))
    assert cells_of(book) == {"A1": "1", "B3": "2"}
