"""El XML que no se edita queda idéntico, y lo escrito se vuelve a leer igual."""

from __future__ import annotations

import pytest

from domain.sheets.cells import Cell, CellError, Formula
from services.ooxml.package import PackageError
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.sheet_writer import patch_sheet
from services.ooxml.xml_names import MAIN

NS = MAIN.strip("{}")


def sheet(body: str) -> bytes:
    return (
        f'<worksheet xmlns="{NS}"><dimension ref="B2:B4"/>{body}<z a="1>2" /></worksheet>'.encode()
    )


ROWS = (
    '<sheetData><row  r="2" spans="2:2" ht="20"><c r="B2" s="3" t="s"><v>0</v></c></row>'
    '<row r="4"><c r="B4"/></row></sheetData>'
)


@pytest.mark.parametrize(
    ("position", "cell", "old", "new"),
    [
        (
            (2, 2),
            Cell(1.0, None, 3),
            '<c r="B2" s="3" t="s"><v>0</v></c>',
            '<c r="B2" s="3"><v>1</v></c>',
        ),
        ((4, 2), Cell(True), '<c r="B4"/>', '<c r="B4" t="b"><v>1</v></c>'),
        ((4, 2), Cell(None, Formula("A1<2")), '<c r="B4"/>', '<c r="B4"><f>A1&lt;2</f></c>'),
        ((3, 2), Cell(0.1), '<row r="4">', '<row r="3"><c r="B3"><v>0.1</v></c></row><row r="4">'),
    ],
)
def test_only_the_cell_changes(position, cell, old, new):
    before = sheet(ROWS)
    assert patch_sheet(before, {position: cell}).decode() == before.decode().replace(old, new)


def test_cells_go_in_order_and_dimension_grows():
    cells = {(2, 1): Cell(1.0), (2, 9): Cell(2.0), (9, 3): Cell(3.0), (1, 2): Cell(4.0)}
    after = patch_sheet(sheet(ROWS), cells).decode()
    assert '<dimension ref="A1:I9"/>' in after
    # Sin spans: ya no dice la verdad y es opcional.
    assert '<row  r="2" ht="20"><c r="A2">' in after
    order = [after.index(f'r="{name}"') for name in ("B1", "A2", "B2", "I2", "B4", "C9")]
    assert order == sorted(order)


@pytest.mark.parametrize(
    "body", ["<sheetData/>", "<sheetData></sheetData>", '<sheetData><row r="5"/></sheetData>']
)
def test_empty_places(body):
    cells = {(5, 2): Cell("a"), (5, 1): Cell("b"), (7, 1): Cell(1.0)}
    found = read_sheet(patch_sheet(sheet(body), cells), [])
    assert {(r, c): cell for r, row in found.rows.items() for c, cell in row.items()} == cells


@pytest.mark.parametrize(
    "value",
    [" a ", "a\nb", "a\r\nb", "<&>\"'", "_x000D_", "\x01", "ñ é 日本 😀", "", "=1+1"]
    + [1e-7, 1e300, -0.1, 123456789012345680.0, 0.0, True, False, CellError("#N/A")],
)
def test_values_survive(value):
    for cell in (Cell(value), Cell(value, Formula('IF(A1="<",1,2)'), 2)):
        found = read_sheet(patch_sheet(sheet(ROWS), {(4, 2): cell}), ["x"])
        assert found.cell(4, 2) == cell


def test_a_row_that_fits_its_text_leaves_the_height_to_excel():
    """Con dyDescent, Excel se fía del alto del archivo; sin él, mide el texto al abrir."""
    rows = (
        '<sheetData><row r="2" ht="20" x14ac:dyDescent="0.25" hidden="0"><c r="B2"/></row>'
        '<row r="3" ht="20" x14ac:dyDescent="0.25"/><row r="4" ht="9" x14ac:dyDescent="0.2"/>'
        "</sheetData>"
    )
    before = sheet(rows).replace(b"<worksheet", b'<worksheet xmlns:x14ac="urn:x"')
    cells = {(2, 2): Cell("a\nb"), (7, 1): Cell("c\nd")}
    after = patch_sheet(before, cells, {2: 41.25, 3: None, 7: 30.0}).decode()
    assert '<row r="2" ht="41.25" hidden="0"><c r="B2" ' in after
    assert '<row r="3"/><row r="4" ht="9" x14ac:dyDescent="0.2"/>' in after
    assert '<row r="7" ht="30"><c r="A7" ' in after


def test_prefixed_sheet():
    data = f'<x:worksheet xmlns:x="{NS}"><x:sheetData><x:row r="1"/></x:sheetData></x:worksheet>'
    after = patch_sheet(data.encode(), {(1, 1): Cell("a")})
    assert (
        b'<x:row r="1"><x:c r="A1" t="inlineStr"><x:is><x:t>a</x:t></x:is></x:c></x:row>' in after
    )


def test_other_encoding_is_rejected():
    data = f'<?xml version="1.0" encoding="ISO-8859-1"?><worksheet xmlns="{NS}"/>'
    with pytest.raises(PackageError, match="UTF-8"):
        patch_sheet(data.encode(), {(1, 1): Cell(1.0)})
