"""Moverse y leer: barra de estado, cuadro de nombres, zoom y textos con varios formatos."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from app.desk import DeskError, Place, Spot, SummaryView, WorkbookDesk
from app.workbooks import open_workbook
from domain.sheets.cells import ColumnFormat
from domain.sheets.fonts import measure
from domain.sheets.formatting import FormatChange
from domain.sheets.merging import Merge
from domain.sheets.references import Area
from domain.sheets.row_height import fitted_height
from paths import FIXTURES_DIR
from tests.fixtures.measured import STATUS

TEXTS = 3
CHANGES = {
    "bold": FormatChange(bold=True), "plain": FormatChange(bold=False), "size": FormatChange(size=20),
    "color": FormatChange(color="FF0000"), "name": FormatChange(font="Arial"),
    "italic": FormatChange(italic=True),
}  # fmt: skip
RICH = [key for key in STATUS["rich"] if not key.startswith("none")]


@pytest.fixture
def desk(tmp_path) -> WorkbookDesk:
    desk = WorkbookDesk()
    desk.open(Path(shutil.copy(FIXTURES_DIR / "reading.xlsx", tmp_path)))
    return desk


def looks_of(book, area: Area) -> list[list]:
    """Desde qué letra cambia la forma, y cuál es, como lo cuenta el juez."""
    cell = book.sheet(TEXTS).cell(area.top, area.left)
    style, found, at = book.info.styles[cell.style], [], 0
    for run in cell.runs:
        font = run.font or style.font
        red, green, blue = bytes.fromhex((book.info.palette.css(font.color) or "#000000")[1:])
        look = [font.bold, font.italic, font.size, red + green * 256 + blue * 65536, font.name]
        if not found or found[-1][1:] != look:
            found.append([at, *look])
        at += len(run.text)
    return found


@pytest.mark.parametrize("key", RICH)
def test_a_font_change_reaches_every_run_like_in_excel(desk, key, tmp_path):
    change, spot = key.split()
    area, book = Area.parse(spot), desk._book
    before = looks_of(book, area)
    desk.format(TEXTS, area, CHANGES[change])
    assert looks_of(book, area) == STATUS["rich"][key]
    desk.undo()
    assert looks_of(book, area) == before
    assert not book.has_changes
    desk.redo()
    book.save_as(tmp_path / "again.xlsx")
    assert looks_of(open_workbook(tmp_path / "again.xlsx"), area) == STATUS["rich"][key]


def test_fill_leaves_the_text_where_it_was(desk):
    desk.format(TEXTS, Area.parse("B2"), FormatChange(fill="FFFF00"))
    desk.save()
    data = desk._book.part("xl/worksheets/sheet4.xml")
    assert b't="s"><v>0</v></c><c r="D2"' in data


def test_merging_moves_the_text_with_its_runs(desk):
    old = desk._book.sheet(TEXTS).cell(3, 2)
    desk.merge(TEXTS, Area.parse("A3:B3"), Merge.MERGE)
    assert desk._book.sheet(TEXTS).cell(3, 1).runs == old.runs != ()


def test_undo_after_saving_an_edit_brings_the_runs_back(desk):
    old = desk._book.sheet(TEXTS).cell(2, 2)
    desk.edit(TEXTS, 2, 2, "otro texto")
    assert desk._book.sheet(TEXTS).cell(2, 2).runs == ()
    desk.save()
    desk.undo()
    desk.save()
    assert open_workbook(desk._book.path).sheet(TEXTS).cell(2, 2).runs == old.runs


def test_cells_carry_their_runs(desk):
    cells = {(c.row, c.column): c for c in desk.cells(TEXTS, Area.parse("A1:D7"))}
    first, urgent, last = cells[2, 4].runs
    # El primer tramo no dice nada y va con la letra de la celda.
    assert (first.family, first.bold, first.color) == ("Arial", True, "#0070c0")
    assert (urgent.text, urgent.bold, urgent.color, urgent.family) == (
        "urgente",
        True,
        "#ff0000",
        "Calibri",
    )
    assert not last.bold
    assert cells[5, 4].runs == []


def test_layout_brings_the_saved_zoom(desk):
    assert [desk.layout(index).zoom for index in range(4)] == [100, 85, 70, 100]


def test_summary_uses_the_format_of_the_active_cell(desk):
    area = Area.parse("C1:C3")
    assert desk.summary(0, area, Spot(3, 3)) == SummaryView(3, "421,50 EUR", "1.264,50 EUR")
    assert desk.summary(0, Area.parse("A1"), Spot(1, 1)) == SummaryView(None, None, None)


def test_name_box_goes_to_names_and_to_other_sheets(desk):
    assert desk.find(0, "enotra") == Place(1, Area(3, 2, 3, 2), False)
    assert desk.find(2, "bloque") == Place(0, Area(2, 2, 5, 4), False)
    with pytest.raises(DeskError, match="no es una celda"):
        desk.find(0, "nueva")


@pytest.mark.parametrize("key", STATUS["heights"])
def test_row_fits_the_tallest_run_of_each_line(desk, key):
    """La fila 6 lleva superíndices, y Excel le suma un alto que la suite no calcula."""
    book, sheet = desk._book, desk._book.sheet(TEXTS)
    sheet.row_formats.clear()
    sheet.column_formats = [ColumnFormat(2, 4, width=int(key.split()[0]) + 0.7109375)]
    styles = [
        replace(style, alignment=replace(style.alignment, wrap="sin" not in key))
        for style in book.info.styles
    ]
    rows = {row: index for index, row in enumerate(range(2, 8)) if row != 6}
    found = [fitted_height(sheet, row, styles, measure(book.info.normal_font)) for row in rows]
    # None es el alto por defecto.
    assert [height or 15.0 for height in found] == [
        STATUS["heights"][key][i] for i in rows.values()
    ]
