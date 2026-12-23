"""El XML que no se edita queda idéntico, y lo escrito se vuelve a leer igual."""

from __future__ import annotations

import pytest

from domain.sheets.cells import Cell, CellError, Formula
from domain.sheets.references import Area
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


def test_only_a_height_changes():
    after = patch_sheet(sheet(ROWS), {}, {4: 30.0}).decode()
    assert after == sheet(ROWS).decode().replace('<row r="4">', '<row r="4" ht="30">')


RESULTS = [
    # El valor es el mismo, escrito de otra forma: no se toca.
    ('<c r="A1"><f>B1</f><v>1.50</v></c>', 1.5, None),
    ('<c r="A1" t="n"><f>B1</f><v>3</v></c>', 3.0, None),
    ('<c r="A1" t="str"><f>B1</f><v>a&amp;b</v></c>', "a&b", None),
    ('<c r="A1"><f>B1</f></c>', None, None),
    # Solo cambia el valor; la fórmula y sus atributos quedan como vienen.
    (
        '<c  r="A1" s="4" cm="1"><f t="shared" ref="A1:A9" si="0" ca="1">B1 +1</f><v>1</v></c>',
        2.0,
        '<c  r="A1" s="4" cm="1"><f t="shared" ref="A1:A9" si="0" ca="1">B1 +1</f><v>2</v></c>',
    ),
    (
        '<c r="A1"><f t="shared" si="0"/><v>1</v></c>',
        "<x>",
        '<c r="A1" t="str"><f t="shared" si="0"/><v>&lt;x&gt;</v></c>',
    ),
    (
        '<c r="A1" t="e" vm="1"><f>B1</f><v>#VALUE!</v><extLst/></c>',
        7.0,
        '<c r="A1"><f>B1</f><v>7</v><extLst/></c>',
    ),
    ('<c r="A1" t="b"><f>B1</f><v>1</v></c>', 1.0, '<c r="A1"><f>B1</f><v>1</v></c>'),
    ('<c r="A1"><f>B1</f><v>1</v></c>', True, '<c r="A1" t="b"><f>B1</f><v>1</v></c>'),
    ('<c r="A1"><f>B1</f><v/></c>', 5.0, '<c r="A1"><f>B1</f><v>5</v></c>'),
    ('<c r="A1"><f>B1</f><v>1</v></c>', None, '<c r="A1"><f>B1</f></c>'),
    # Sin valor en el archivo, va detrás de la fórmula.
    (
        '<c r="A1"><f>B1</f><extLst/></c>',
        CellError("#N/A"),
        '<c r="A1" t="e"><f>B1</f><v>#N/A</v><extLst/></c>',
    ),
    ('<c r="A1"><f t="shared" si="0"/></c>', 5.0, '<c r="A1"><f t="shared" si="0"/><v>5</v></c>'),
    # Sin preserve, Excel quita los espacios de los extremos.
    (
        '<c r="A1"><f>B1</f><v>1</v></c>',
        " a ",
        '<c r="A1" t="str"><f>B1</f><v xml:space="preserve"> a </v></c>',
    ),
    # Las demás celdas de una matriz no tienen fórmula propia.
    ('<c r="A1" s="2"/>', "a", '<c r="A1" s="2" t="str"><v>a</v></c>'),
    (
        '<c r="A1" t="inlineStr"><is><t>v</t></is></c>',
        "a",
        '<c r="A1" t="str"><v>a</v></c>',
    ),
]


@pytest.mark.parametrize(("cell", "value", "new"), RESULTS)
def test_a_result_changes_only_the_value(cell, value, new):
    before = sheet(f'<sheetData><row r="1" spans="1:2">{cell}<c r="B1"/></row></sheetData>')
    before = before.replace(b"B2:B4", b"A1:B1")
    after = patch_sheet(before, {}, results={(1, 1): Cell(value, Formula("otra"), 9)})
    assert after.decode() == before.decode().replace(cell, new or cell)


def test_a_result_without_a_cell_is_added_as_a_result():
    results = {(2, 3): Cell("a", None, 3), (3, 2): Cell(2.0)}
    after = patch_sheet(sheet(ROWS), {}, results=results).decode()
    assert '<c r="C2" s="3" t="str"><v>a</v></c></row>' in after
    assert '<row r="3"><c r="B3"><v>2</v></c></row>' in after


def test_an_edited_cell_is_written_whole_even_if_it_was_recalculated():
    edited = Cell(5.0, Formula("A1"), 1)
    after = patch_sheet(sheet(ROWS), {(2, 2): edited}, results={(2, 2): edited}).decode()
    assert '<c r="B2" s="1"><f>A1</f><v>5</v></c>' in after


def test_an_edited_formula_keeps_the_spaces_of_its_result():
    after = patch_sheet(sheet(ROWS), {(4, 2): Cell("a ", Formula("A1"))}).decode()
    assert '<c r="B4" t="str"><f>A1</f><v xml:space="preserve">a </v></c>' in after


def test_prefixed_result():
    data = (
        f'<x:worksheet xmlns:x="{NS}"><x:sheetData><x:row r="1"><x:c r="A1"><x:f>B1</x:f></x:c>'
        "</x:row></x:sheetData></x:worksheet>"
    )
    after = patch_sheet(data.encode(), {}, results={(1, 1): Cell(True)})
    assert b'<x:c r="A1" t="b"><x:f>B1</x:f><x:v>1</x:v></x:c>' in after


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


FILTER = '<autoFilter ref="B2:B4"><filterColumn colId="0"/></autoFilter>'
AFTER = '<phoneticPr fontId="1"/><conditionalFormatting sqref="B2"/><pageMargins left="1"/>'


@pytest.mark.parametrize("data", [ROWS, "<sheetData/>"])
@pytest.mark.parametrize("between", ["", FILTER, "<sheetProtection/><customSheetViews/>"])
def test_merged_cells_go_where_the_standard_says(data, between):
    """Fuera de su sitio, Excel no abre el libro."""
    before = sheet(data + between + AFTER)
    new = '<mergeCells count="2"><mergeCell ref="B2:C3"/><mergeCell ref="D1:D2"/></mergeCells>'
    after = patch_sheet(before, {}, merged=[Area.parse("B2:C3"), Area.parse("D1:D2")])
    assert after.decode() == before.decode().replace(AFTER, new + AFTER)


def test_merged_cells_replace_the_old_ones_and_can_go_away():
    old = '<mergeCells count="1"><mergeCell ref="B2:C2"/></mergeCells>'
    before = sheet(ROWS + old + AFTER).decode()
    new = old.replace("B2:C2", "B2:D2")
    assert patch_sheet(before.encode(), {}, merged=[Area.parse("B2:D2")]).decode() == (
        before.replace(old, new)
    )
    assert patch_sheet(before.encode(), {}, merged=[]).decode() == before.replace(old, "")
    assert patch_sheet(before.encode(), {}).decode() == before
