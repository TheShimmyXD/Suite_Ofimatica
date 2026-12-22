"""Casos de la norma que los libros de muestra no traen o traen pocas veces."""

from __future__ import annotations

import pytest

from domain.sheets.cells import Cell, CellError, Formula, FormulaKind
from domain.sheets.references import Area
from services.ooxml.package import PackageError
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.xml_names import MAIN


def read(body: str, strings: list[str] | None = None, prefix: str = ""):
    tag = f"{prefix}:worksheet" if prefix else "worksheet"
    declaration = f"xmlns:{prefix}" if prefix else "xmlns"
    return read_sheet(
        f'<{tag} {declaration}="{MAIN.strip("{}")}">{body}</{tag}>'.encode(), strings or []
    )


@pytest.mark.parametrize(
    ("cell", "value"),
    [
        ('<c r="A1"><v>1.5</v></c>', 1.5),
        ('<c r="A1" t="s"><v>1</v></c>', "dos"),
        ('<c r="A1" t="str"><f>B1</f><v></v></c>', ""),
        ('<c r="A1" t="b"><v>1</v></c>', True),
        ('<c r="A1" t="e"><v>#N/A</v></c>', CellError("#N/A")),
        ('<c r="A1" t="inlineStr"><is><t xml:space="preserve"> a&amp;b </t></is></c>', " a&b "),
        ('<c r="A1" t="inlineStr"><is><r><t>a</t></r><r><t>b</t></r></is></c>', "ab"),
        ('<c r="A1" t="inlineStr"><is><t>a</t><rPh sb="0" eb="1"><t>x</t></rPh></is></c>', "a"),
        ('<c r="A1" t="str"><v>a_x000D_b</v></c>', "a\rb"),
        ('<c r="A1" s="3"/>', None),
        ('<c r="A1" t="n"/>', None),
    ],
)
def test_cell_values(cell, value):
    sheet = read(f'<sheetData><row r="1">{cell}</row></sheetData>', ["uno", "dos"])
    found = sheet.cell(1, 1).value
    assert found == value
    assert type(found) is type(value)


def test_cells_without_reference_follow_the_previous_one():
    sheet = read("<sheetData><row><c><v>1</v></c><c><v>2</v></c></row><row><c/></row></sheetData>")
    assert (sheet.cell(1, 2), sheet.cell(2, 1)) == (Cell(2.0), Cell())


def test_formulas():
    sheet = read(
        '<sheetData><row r="1"><c r="A1"><f t="shared" ref="A1:A2" si="0">B1*2</f><v>4</v></c>'
        '<c r="C1"><f t="array" ref="C1:C2">SUM(B1:B2)</f></c></row>'
        '<row r="2"><c r="A2"><f t="shared" si="0"/><v>6</v></c></row></sheetData>'
    )
    assert sheet.cell(1, 1).formula == Formula("B1*2", FormulaKind.SHARED, Area(1, 1, 2, 1), 0)
    assert sheet.cell(2, 1) == Cell(6.0, Formula("", FormulaKind.SHARED, None, 0))
    assert sheet.cell(1, 3).formula.kind is FormulaKind.ARRAY


def test_prefixed_names_are_read_too():
    sheet = read(
        '<x:sheetData><x:row r="1"><x:c r="A1"><x:v>1</x:v></x:c></x:row></x:sheetData>', prefix="x"
    )
    assert sheet.cell(1, 1) == Cell(1.0)


@pytest.mark.parametrize(
    "body",
    [
        "<sheetData>",
        '<sheetData><row r="1"><c r="A1"><v>abc</v></c></row></sheetData>',
        '<sheetData><row r="1"><c r="A1" t="s"><v>9</v></c></row></sheetData>',
    ],
)
def test_damaged_sheet_is_rejected(body):
    with pytest.raises(PackageError):
        read(body)
