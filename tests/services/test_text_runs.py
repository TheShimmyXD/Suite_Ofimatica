"""Los textos con varios formatos: cómo se leen y cómo vuelven al archivo."""

from __future__ import annotations

from xml.etree import ElementTree

import pytest

from domain.sheets.cells import Cell, TextRun
from domain.sheets.styles import Color, ColorKind, Font
from paths import FIXTURES_DIR
from services.ooxml.package import read_package
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.sheet_writer import patch_sheet
from services.ooxml.text_runs import read_runs
from services.ooxml.workbook_reader import read_shared_strings
from services.ooxml.xml_names import MAIN
from tests.fixtures.measured import STATUS

NS = MAIN.strip("{}")
PACKAGE = read_package((FIXTURES_DIR / "reading.xlsx").read_bytes())
SHEET = read_sheet(PACKAGE.parts["xl/worksheets/sheet4.xml"].data, *read_shared_strings(PACKAGE))
RED = Color(ColorKind.RGB, "FFFF0000")


def item(body: str) -> ElementTree.Element:
    return ElementTree.fromstring(f'<si xmlns="{NS}">{body}</si>')


@pytest.mark.parametrize("spot", ["B2", "B3", "B4", "D2"])
def test_runs_are_the_ones_excel_sees(spot):
    cell = SHEET.cell(int(spot[1]), ord(spot[0]) - ord("A") + 1)
    own = Font("Arial", 14.0, bold=True) if spot == "D2" else Font("Calibri", 11.0)
    starts, found = 0, []
    for run in cell.runs:
        font = run.font or own
        look = [font.bold, font.italic, font.size, font.name]
        if not found or found[-1][1:] != look:
            found.append([starts, *look])
        starts += len(run.text)
    expected = []
    for at, bold, italic, size, _, name in STATUS["rich"][f"none {spot}"]:
        if not expected or expected[-1][1:] != [bold, italic, size, name]:
            expected.append([at, bold, italic, size, name])
    assert found == expected


def test_shared_and_inline_texts_read_the_same():
    shared, inline = SHEET.cell(2, 2), SHEET.cell(7, 2)
    assert shared.runs == inline.runs
    assert shared.value == inline.value == "".join(run.text for run in shared.runs)


def test_scripts_line_breaks_and_plain_texts():
    assert [run.script for run in SHEET.cell(6, 2).runs][:4] == [
        None,
        "superscript",
        None,
        "subscript",
    ]
    assert SHEET.cell(5, 2).value.count("\n") == 2
    assert SHEET.cell(5, 4).runs == ()


def test_a_text_without_looks_has_no_runs():
    assert read_runs(item("<r><t>uno</t></r><r><t> dos</t></r>")) == ()
    assert read_runs(item("<t>uno</t>")) == ()


def test_written_runs_read_back_the_same():
    font = Font("Arial & Co", 9.5, True, True, True, "double", RED)
    runs = (
        TextRun(" uno_x0041_ "),
        TextRun("d\ros\n", font),
        TextRun("2", Font(size=8.0), "subscript"),
    )
    before = f'<worksheet xmlns="{NS}"><sheetData/></worksheet>'.encode()
    cell = Cell("".join(run.text for run in runs), runs=runs)
    assert read_sheet(patch_sheet(before, {(2, 2): cell}), []).cell(2, 2) == cell


@pytest.mark.parametrize(
    ("view", "zoom"),
    [('zoomScale="85"', 85), ("", 100), ('zoomScale="0"', 100), ('zoomScale="900"', 100)],
)
def test_reads_the_saved_zoom(view, zoom):
    data = f'<worksheet xmlns="{NS}"><sheetViews><sheetView {view} workbookViewId="0"/></sheetViews><sheetData/></worksheet>'
    assert read_sheet(data.encode(), []).zoom == zoom


def test_zoom_is_the_one_excel_opens_with():
    names = [f"xl/worksheets/sheet{i}.xml" for i in range(1, 5)]
    found = [
        read_sheet(PACKAGE.parts[name].data, *read_shared_strings(PACKAGE)).zoom for name in names
    ]
    assert found == [zoom for zoom, _ in STATUS["saved"]]
