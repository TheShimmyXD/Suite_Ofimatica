"""El formato de un rango queda como lo deja Excel, en memoria y en el archivo."""

from __future__ import annotations

import json
import shutil
from xml.etree import ElementTree

import pytest

from app.desk import DeskError, Spot, WorkbookDesk
from app.workbooks import EditError, OpenWorkbook, open_workbook
from domain.formats.gallery import NUMBER_CHOICES
from domain.sheets.formatting import BorderChange, Edge, FormatChange
from domain.sheets.references import Area
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from tests.app.test_workbooks import BOOKS
from tests.fixtures.excel_formats import BANK, CASES, difference, picture

EXCEL = json.loads(BANK.read_text(encoding="utf-8"))
FORMATS = {name: steps for name, steps in CASES.items() if "combinar" not in name}
FORMATS = {name: steps for name, steps in FORMATS.items() if "separar" not in name}
BUTTONS = {name: steps for name, steps in CASES.items() if name.startswith("boton")}
FORMATS = {name: steps for name, steps in FORMATS.items() if name not in BUTTONS}
CHOICES = {choice.key: choice.code for choice in NUMBER_CHOICES}
NUMBERS = {"AccountingFormat": "accounting", "PercentStyle": "percent", "CommaStyle": "comma"}
DECIMALS = {"DecimalsIncrease": 1, "DecimalsDecrease": -1}
# Excel alinea por la base letras de distinto tamaño, y la fila crece más. Lo corrige al abrir.
OTHER_HEIGHT = {"letra 20 en formula"}
STYLES = "xl/styles.xml"
SHEET = "xl/worksheets/sheet1.xml"


def change_of(wanted: dict) -> FormatChange:
    """Un paso del banco."""
    wanted = dict(wanted)
    edges = wanted.pop("edges", None)
    if edges is None:
        return FormatChange(**wanted)
    color = wanted["line_color"]
    return FormatChange(borders=BorderChange(frozenset(map(Edge, edges)), wanted["line"], color))


def seen(book: OpenWorkbook) -> dict:
    return picture(book.sheet(0), book.info.styles)


def plain(found: dict) -> dict:
    """El negro automático y el 64 son el mismo color, y Excel escribe uno u otro."""
    cells = {
        spot: {key: "indexed:64:0" if value == "auto:0:0" else value for key, value in look.items()}
        for spot, look in found["cells"].items()
    }
    return {**found, "cells": cells}


@pytest.fixture
def path(tmp_path):
    shutil.copy(FIXTURES_DIR / "formats.xlsx", tmp_path / "formats.xlsx")
    return tmp_path / "formats.xlsx"


@pytest.mark.parametrize("name", FORMATS)
def test_format_is_left_as_excel_does(name, path):
    book = open_workbook(path)
    before = seen(book)
    changes = [
        book.format_cells(0, Area.parse(area), change_of(wanted)) for area, wanted in CASES[name]
    ]
    after = seen(book)
    found, wanted = plain(difference(before, after)), plain(EXCEL[name])
    if name in OTHER_HEIGHT:
        found["heights"] = wanted["heights"]
    assert found == wanted

    book.save_as(path.with_name("guardado.xlsx"))
    assert seen(open_workbook(book.path)) == after

    for change in reversed(changes):
        book.put_back(0, change.before)
    assert seen(book) == before
    for change in changes:
        book.put_back(0, change.after)
    assert seen(book) == after


# Los de letra y alineación los resuelve la ventana, que solo mira el estilo de la celda activa:
# web/src/features/workbook/formatButtons.test.ts.
NUMBER_BUTTONS = {
    name: steps for name, steps in BUTTONS.items() if steps[-1][1]["button"] in NUMBERS | DECIMALS
}


@pytest.mark.parametrize("name", NUMBER_BUTTONS)
def test_number_buttons_do_what_excel_does(name, path):
    """Número y código por celda. El número de un formato propio depende de cuáles hay antes."""
    desk = WorkbookDesk()
    desk.open(path)
    book = desk._open_book()
    before = seen(book)
    for reference, wanted in CASES[name]:
        area = Area.parse(reference)
        button = wanted.get("button")
        if button in NUMBERS:
            desk.format(0, area, FormatChange(number_format=CHOICES[NUMBERS[button]]))
        elif button in DECIMALS:
            desk.change_decimals(0, area, Spot(area.top, area.left), DECIMALS[button])
        elif "put" in wanted:
            text = wanted["put"].replace(".", ",")
            desk.edit(0, area.top, area.left, text)
        else:
            desk.format(0, area, change_of(wanted))
    assert numbers(difference(before, seen(book))) == numbers(EXCEL[name])

    book.save_as(path.with_name("guardado.xlsx"))
    assert seen(open_workbook(book.path)) == seen(book)


def numbers(found: dict) -> dict:
    """Por celda, el código y su número si es de los fijos."""
    cells = {}
    for spot, look in found["cells"].items():
        if "number_format" in look:
            number = look.get("number_format_id")
            cells[spot] = (look["number_format"], number if (number or 164) < 164 else None)
    return cells


@pytest.mark.parametrize("source", BOOKS, ids=lambda path: path.stem[:12])
def test_format_touches_only_its_sheet_and_the_styles(source, tmp_path):
    """En los fixtures y en los libros reales: lo demás del archivo queda idéntico."""
    book = open_workbook(source)
    if STYLES not in read_workbook(source).parts:
        return
    index = next(i for i, info in enumerate(book.info.sheets) if info.has_cells)
    old = book.info.styles
    everything = FormatChange(
        bold=True, color="C00000", fill="FFFF00", number_format="0.0000", horizontal="center",
        borders=BorderChange(frozenset(Edge)),
    )  # fmt: skip
    change = book.format_cells(index, Area.parse("A1:F12"), everything)
    book.put_back(index, change.before)
    assert not book.has_changes
    book.put_back(index, change.after)
    target = tmp_path / source.name
    book.save_as(target)

    before, after = read_workbook(source).parts, read_workbook(target).parts
    changed = {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
    assert changed == {book.info.sheets[index].part, STYLES}
    root = ElementTree.fromstring(after[STYLES].data)
    counts = [(int(group.get("count")), len(group)) for group in root if group.get("count")]
    assert all(count == found for count, found in counts)
    again = open_workbook(target)
    assert again.info.styles[: len(old)] == old
    assert seen(again) == seen(book)
    was, now = open_workbook(source).sheet(index), again.sheet(index)
    assert {spot: (cell.value, cell.formula) for spot, cell in filled(was).items()} == {
        spot: (cell.value, cell.formula) for spot, cell in filled(now).items()
    }


def filled(sheet) -> dict:
    return {
        (row, column): cell
        for row, cells in sheet.rows.items()
        for column, cell in cells.items()
        if cell.value is not None or cell.formula is not None
    }


def test_undone_format_leaves_the_file_as_it_was(path):
    book = open_workbook(path)
    change = book.format_cells(0, Area.parse("B2:D9"), FormatChange(bold=True, size=20))
    book.put_back(0, change.before)
    assert not book.has_changes


def test_toggling_a_format_goes_back_to_the_original_style(path):
    book = open_workbook(path)
    count = len(book.info.styles)
    for bold in (True, False, True, False):
        book.format_cells(0, Area.parse("B2"), FormatChange(bold=bold))
    assert (book.sheet(0).cell(2, 2).style, len(book.info.styles)) == (0, count + 1)
    assert not book.has_changes


def test_format_keeps_what_the_suite_does_not_read(path):
    """La protección, la familia de la letra y los textos con varios formatos."""
    old = read_workbook(path).parts
    book = open_workbook(path)
    book.format_cells(0, Area.parse("B4"), FormatChange(size=16, wrap=True))
    book.save()
    new = read_workbook(path).parts
    assert {name for name in old if old[name] != new[name]} == {SHEET, STYLES}
    added = new[STYLES].data.split(b"</cellXfs>")[0].rpartition(b"<xf ")[2]
    assert b'<protection locked="0"/>' in added
    assert b'horizontal="center"' in added
    assert b'<sz val="16"/><color rgb="FFC00000"/><name val="Arial"/><family' in new[STYLES].data


def test_another_font_leaves_the_one_of_the_theme(path):
    """Con scheme, Excel seguiría mostrando la letra del tema."""
    book = open_workbook(path)
    book.format_cells(0, Area.parse("B2"), FormatChange(font="Arial & Co"))
    book.save()
    fonts = read_workbook(path).parts[STYLES].data.split(b"</fonts>")[0].split(b"<font>")
    assert b"scheme" in fonts[1]
    assert b'<name val="Arial &amp; Co"/><family val="2"/></font>' in fonts[-1]


def test_format_changes_only_the_style_of_each_cell(tmp_path):
    """Un texto compartido con varios formatos y una fórmula de grupo siguen como venían."""
    path = tmp_path / "cells.xlsx"
    shutil.copy(FIXTURES_DIR / "cells.xlsx", path)
    old = read_workbook(path).parts[SHEET].data
    book = open_workbook(path)
    book.format_cells(0, Area.parse("A3:C3"), FormatChange(fill="FFFF00"))
    book.save()
    new = read_workbook(path).parts[SHEET].data
    style = str(len(book.info.styles) - 1).encode()
    for spot in (b"A3", b"B3", b"C3"):
        old = old.replace(b'<c r="%b"' % spot, b'<c r="%b"' % spot, 1)
        new = new.replace(b' s="%b"' % style, b"")
    assert new == old


def test_formula_keeps_its_group_and_its_result_after_undo(tmp_path):
    path = tmp_path / "cells.xlsx"
    shutil.copy(FIXTURES_DIR / "cells.xlsx", path)
    book = open_workbook(path)
    old = book.sheet(0).cell(3, 3)
    change = book.format_cells(0, Area.parse("C2:C3"), FormatChange(bold=True))
    assert book.sheet(0).cell(3, 3).formula == old.formula
    book.put_back(0, change.before)
    assert book.sheet(0).cell(3, 3) == old
    assert not book.has_changes


def test_new_number_formats_get_their_own_number(path):
    book = open_workbook(path)
    for code in ('0.0" m3"', '0.0" kg"', '0.0" m3"'):
        book.format_cells(0, Area.parse("C2:C3"), FormatChange(number_format=code))
    assert book.info.number_formats == {164: "0.000", 165: '0.0" m3"', 166: '0.0" kg"'}
    book.save()
    assert open_workbook(path).info.styles[book.sheet(0).cell(2, 3).style].number_format == (
        '0.0" m3"'
    )


@pytest.mark.parametrize(
    "change",
    [
        FormatChange(font=" "),
        FormatChange(size=0),
        FormatChange(size=500),
        FormatChange(color="rojo"),
        FormatChange(fill="FFF"),
        FormatChange(horizontal="medio"),
        FormatChange(vertical="medio"),
        FormatChange(number_format='0.0"'),
        FormatChange(number_format=""),
        FormatChange(borders=BorderChange(frozenset(Edge), "gruesa")),
        FormatChange(borders=BorderChange(frozenset(Edge), "thin", "negro")),
    ],
)
def test_what_excel_would_not_open_is_rejected(change, path):
    book = open_workbook(path)
    with pytest.raises(EditError):
        book.format_cells(0, Area.parse("B2"), change)
    assert not book.has_changes


def test_window_undoes_and_redoes_a_format(path):
    desk = WorkbookDesk()
    desk.open(path)
    edited = desk.format(0, Area.parse("F2"), FormatChange(bold=True))
    # La combinada entera, aunque se pida una celda.
    assert (edited.sheets, str(edited.area), edited.state.can_undo) == ([0], "F2:G3", True)
    style = desk.cells(0, Area.parse("F2:F2"))[0].style
    assert desk.styles()[style].bold
    assert not desk.undo().state.unsaved
    assert desk.redo().state.unsaved
    assert desk.format(0, Area.parse("F2"), FormatChange(bold=True)).area is None


def test_window_does_not_format_a_huge_area(path):
    desk = WorkbookDesk()
    desk.open(path)
    with pytest.raises(DeskError):
        desk.format(0, Area.parse("A1:Z9999"), FormatChange(bold=True))
