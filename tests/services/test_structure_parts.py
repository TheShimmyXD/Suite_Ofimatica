"""Insertar y borrar: lo que las muestras de Excel no traen, y que lo ajeno no se toca."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from domain.sheets.editing import EditError, own_formula
from domain.sheets.shifting import Shift
from services.ooxml.package import Package, Part
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.structure.lines import shift_package
from services.ooxml.structure.sheets import delete_sheet, insert_sheet
from services.ooxml.workbook_reader import read_workbook_info
from services.ooxml.xml_tree import parse_tree
from tests.fixtures.xlsx_package import DOC_REL, HEAD, PKG, Book, build_parts

SHEET = "xl/worksheets/sheet1.xml"
SECOND = "xl/worksheets/sheet2.xml"
WORKBOOK = "xl/workbook.xml"


def book_of(*sheets: str, **more) -> Package:
    parts = build_parts(Book(list(sheets), **more))
    return Package({name: Part(data, (2026, 1, 1, 0, 0, 0), 8) for name, data in parts.items()})


def data(*rows: str) -> str:
    return f"<sheetData>{''.join(rows)}</sheetData>"


def body(package: Package, part: str = SHEET) -> str:
    """Lo que hay dentro de <worksheet>."""
    text = package.parts[part].data.decode()
    return re.search(r"<worksheet[^>]*>(.*)</worksheet>", text, re.DOTALL)[1]


def with_part(package: Package, name: str, text: str) -> Package:
    package.parts[name] = Part(text.encode(), (2026, 1, 1, 0, 0, 0), 8)
    return package


@pytest.mark.parametrize(
    "text",
    [
        b'<?xml version="1.0"?>\r\n<!-- uno --><a  x = "1" ><b/> t &amp; <c y=\'2\'></c ></a >\n',
        b"<p:a xmlns:p='u'><![CDATA[<b>]]><p:b /><?pi x?></p:a>",
    ],
)
def test_a_tree_gives_back_the_same_bytes(text):
    assert parse_tree(text).to_bytes() == text


def test_only_what_changes_in_a_tree_is_written_again():
    tree = parse_tree(b"<a  x='1'><b/>\n <c y=\"2\"/></a>")
    first, second = tree.root.children
    first.text = "1 < 2"
    second.set("y", 'dos "2" & 3')
    second.set("z", None)
    assert tree.to_bytes() == (
        b"<a  x='1'><b>1 &lt; 2</b>\n <c y=\"dos &quot;2&quot; &amp; 3\"/></a>"
    )


def test_the_given_book_and_what_does_not_name_the_sheet_stay_as_they_are():
    package = book_of(
        data('<row r="1"><c r="A1"><v>1</v></c></row>'),
        data('<row  r="1"><c r="A1"><f>B1*2</f><v>0</v></c></row>'),
        data('<row  r="1"><c r="A1"><f>Hoja1!A1</f><v>1</v></c></row>'),
    )
    before = dict(package.parts)
    found = shift_package(package, 0, Shift(1, 1))
    assert package.parts == before
    # calcPr cambia en el libro: Excel tiene que calcular al abrir.
    changed = {name for name in before if before[name] != found.parts[name]}
    assert changed == {SHEET, "xl/worksheets/sheet3.xml", WORKBOOK}
    assert "<f>Hoja1!A2</f>" in body(found, "xl/worksheets/sheet3.xml")


@pytest.mark.parametrize(
    ("name", "written"),
    [
        ("Año", "A&#241;o!B2"),
        ("Año", "SUM(AÑO!B2)"),
        ("Ana's", "'Ana''s'!B2"),
        ("Ana's", "&apos;Ana&apos;&apos;s&apos;!B2"),
        ("R &amp; D", "'R &amp; D'!B2"),
    ],
)
def test_a_sheet_is_found_however_its_name_is_written(name, written):
    package = book_of(data(), data(f'<row r="1"><c r="A1"><f>{written}</f></c></row>'))
    book = package.parts[WORKBOOK]
    renamed = book.data.replace(b'"Hoja1"', f'"{name}"'.encode())
    package.parts[WORKBOOK] = replace(book, data=renamed)
    assert "!B3" in body(shift_package(package, 0, Shift(1, 1)), SECOND)


def test_rows_and_cells_without_their_number_get_the_right_one():
    package = book_of(
        data("<row><c><v>1</v></c></row>", "<row><c><v>2</v></c><c><v>3</v></c></row>")
    )
    assert body(shift_package(package, 0, Shift(2, 2))) == data(
        '<row r="1"><c><v>1</v></c></row>',
        '<row r="4"><c r="A4"><v>2</v></c><c r="B4"><v>3</v></c></row>',
    )
    assert body(shift_package(package, 0, Shift(2, 1, by_columns=True))).endswith(
        '<c r="A2"><v>2</v></c><c r="C2"><v>3</v></c></row></sheetData>'
    )


SHARED = data(
    '<row r="1"><c r="A1"><v>1</v></c><c r="B1"><f t="shared" ref="B1:B4" si="0">A1*2</f></c></row>',
    *(f'<row r="{r}"><c r="B{r}"><f t="shared" si="0"/></c></row>' for r in (2, 3, 4)),
)


@pytest.mark.parametrize(
    ("shift", "formulas", "is_shared"),
    [
        (Shift(1, 2), {3: "A3*2", 4: "A4*2", 5: "A5*2", 6: "A6*2"}, True),
        (Shift(3, 1), {1: "A1*2", 2: "A2*2", 4: "A4*2", 5: "A5*2"}, True),
        (Shift(1, 1, deletes=True), {1: "A1*2", 2: "A2*2", 3: "A3*2"}, False),
        (Shift(3, 1, deletes=True), {1: "A1*2", 2: "A2*2", 3: "A3*2"}, True),
    ],
)
def test_a_shared_formula_is_kept_while_it_is_still_the_same(shift, formulas, is_shared):
    found = shift_package(book_of(SHARED), 0, shift)
    sheet = read_sheet(found.parts[SHEET].data, [])
    cells = {row: own_formula(sheet, row, 2) for row in formulas}
    assert {row: formula.text for row, formula in cells.items()} == formulas
    assert ('t="shared"' in body(found)) == is_shared


def test_a_shared_formula_of_another_sheet_is_split_where_the_rows_enter():
    shared = SHARED.replace("A1*2", "Hoja1!A1")
    found = shift_package(book_of(data(), shared), 0, Shift(3, 1))
    sheet = read_sheet(found.parts[SECOND].data, [])
    texts = [own_formula(sheet, row, 2).text for row in range(1, 5)]
    assert texts == ["Hoja1!A1", "Hoja1!A2", "Hoja1!A4", "Hoja1!A5"]


def test_new_lines_take_the_look_but_not_the_rest_of_their_neighbour():
    row = (
        '<row r="1" s="2" customFormat="1" ht="30" customHeight="1" outlineLevel="1" hidden="1">'
        '<c r="A1" s="1" t="str"><f>1</f><v>x</v></c><c r="C1"><v>1</v></c></row>'
    )
    found = body(shift_package(book_of(data(row)), 0, Shift(2, 1)))
    assert found.endswith(
        '<row r="2" s="2" customFormat="1" ht="30" customHeight="1" outlineLevel="1">'
        '<c r="A2" s="1"/><c r="C2"/></row></sheetData>'
    )
    columns = '<cols><col min="1" max="2" width="20" style="1" hidden="1"/></cols>'
    found = body(shift_package(book_of(columns + data(row)), 0, Shift(2, 1, by_columns=True)))
    assert found.startswith(
        '<cols><col min="1" max="1" width="20" style="1" hidden="1"/><col min="2" max="2" width="20"'
        ' style="1"/><col min="3" max="3" width="20" style="1" hidden="1"/></cols>'
    )
    assert '<c r="B1" s="1"/><c r="D1">' in found


@pytest.mark.parametrize(
    ("place", "shift", "is_refused"),
    [
        ("A1048576", Shift(1, 1), True),
        ("XFD1", Shift(1, 1, by_columns=True), True),
        ("XFD1", Shift(1, 1), False),
        ("A1048576", Shift(1, 1, deletes=True), False),
    ],
)
def test_nothing_with_content_leaves_the_sheet(place, shift, is_refused):
    row = re.sub("[A-Z]", "", place)
    full = book_of(data(f'<row r="{row}"><c r="{place}"><v>1</v></c></row>'))
    empty = book_of(data(f'<row r="{row}"><c r="{place}" s="1"/></row>'))
    shift_package(empty, 0, shift)
    if not is_refused:
        shift_package(full, 0, shift)
        return
    with pytest.raises(EditError, match="No caben"):
        shift_package(full, 0, shift)


def test_a_filter_keeps_its_criteria_on_the_same_column():
    criteria = '<filterColumn colId="{}"><filters><filter val="x"/></filters></filterColumn>'
    package = book_of(
        data() + f'<autoFilter ref="B1:D9">{criteria.format(1)}{criteria.format(2)}</autoFilter>'
    )
    found = body(shift_package(package, 0, Shift(3, 1, deletes=True, by_columns=True)))
    assert f'<autoFilter ref="B1:C9">{criteria.format(1)}</autoFilter>' in found
    found = body(shift_package(package, 0, Shift(1, 1, by_columns=True)))
    assert f'ref="C1:E9">{criteria.format(1)}{criteria.format(2)}<' in found


def test_a_limit_of_a_bar_follows_its_cell_also_in_the_extension():
    package = book_of(
        data()
        + '<conditionalFormatting sqref="A1:A9"><cfRule type="dataBar" priority="1"><dataBar><cfvo '
        'type="num" val="$C$5"/><cfvo type="max"/><color rgb="FF0000FF"/></dataBar></cfRule>'
        '</conditionalFormatting><extLst><ext uri="{1}"><x14:conditionalFormattings>'
        '<x14:conditionalFormatting xmlns:xm="u"><x14:cfRule type="dataBar" id="{A}"><x14:dataBar>'
        '<x14:cfvo type="num"><xm:f>$C$5</xm:f></x14:cfvo></x14:dataBar></x14:cfRule>'
        "<xm:sqref>A1:A9</xm:sqref></x14:conditionalFormatting></x14:conditionalFormattings></ext>"
        "</extLst>"
    )
    found = body(shift_package(package, 0, Shift(3, 1)))
    assert 'val="$C$6"' in found and "<xm:f>$C$6</xm:f>" in found
    assert 'sqref="A1:A10"' in found and "<xm:sqref>A1:A10</xm:sqref>" in found
    gone = body(shift_package(package, 0, Shift(1, 9, deletes=True)))
    assert "onditionalFormatting" not in gone and "extLst" not in gone


def test_a_rule_that_splits_in_the_extension_does_not_repeat_its_id():
    package = book_of(
        data() + '<extLst><ext uri="{1}"><x14:conditionalFormattings><x14:conditionalFormatting '
        'xmlns:xm="u"><x14:cfRule type="expression" id="{A}"><xm:f>A2&gt;1</xm:f></x14:cfRule>'
        "<xm:sqref>B1:B9</xm:sqref></x14:conditionalFormatting></x14:conditionalFormattings></ext>"
        "</extLst>"
    )
    found = body(shift_package(package, 0, Shift(5, 1)))
    ids = re.findall(r' id="([^"]+)"', found)
    assert len(ids) > 1 and len(set(ids)) == len(ids)


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        ('<oleObjects><oleObject progId="x"/></oleObjects>', "objetos incrustados"),
        ("<algoNuevo/>", "algoNuevo"),
        ('<extLst><ext uri="{2}"><x14:sparklineGroups><x14:sparkline><f>A1</f></x14:sparkline>'
         "</x14:sparklineGroups></ext></extLst>", "minigráficos"),
    ],
)  # fmt: skip
def test_what_is_not_known_is_refused_and_says_why(extra, reason):
    with pytest.raises(EditError, match=reason):
        shift_package(book_of(data() + extra), 0, Shift(1, 1))


def test_a_pivot_table_is_refused_on_its_sheet_and_on_its_source():
    source = f"{PKG}/relationships"
    package = book_of(data(), data())
    links = (
        f'{HEAD}<Relationships xmlns="{source}"><Relationship Id="rId1" Target="../p.xml" Type="'
    )
    with_part(package, "xl/p.xml", "<pivotTableDefinition/>")
    with_part(
        package,
        "xl/worksheets/_rels/sheet2.xml.rels",
        f'{links}{DOC_REL}/pivotTable"/></Relationships>',
    )
    with_part(
        package,
        "xl/pivotCache/pivotCacheDefinition1.xml",
        '<d><cacheSource><worksheetSource ref="A1:B2" sheet="hoja1"/></cacheSource></d>',
    )
    for index, reason in ((0, "toma sus datos"), (1, "una tabla dinámica")):
        with pytest.raises(EditError, match=reason):
            shift_package(package, index, Shift(1, 1))


CONTROL_BOX = (
    '<xml xmlns:v="urn:v" xmlns:x="urn:x"><v:shape id="_x0000_s1025"><x:ClientData ObjectType="Drop">'
    "{flags}<x:Anchor>1, 2, 4, 3, 3, 2, 6, 5</x:Anchor><x:FmlaLink>$B$9</x:FmlaLink></x:ClientData>"
    "</v:shape></xml>"
)


@pytest.mark.parametrize(
    ("flags", "anchor"),
    [
        ("", "1, 2, 4, 3, 3, 2, 8, 5"),
        # Aunque se llame así, esa marca es para el que no cambia de tamaño.
        ("<x:SizeWithCells/>", "1, 2, 4, 3, 3, 2, 6, 5"),
        ("<x:MoveWithCells/><x:SizeWithCells/>", "1, 2, 4, 3, 3, 2, 6, 5"),
    ],
)
def test_a_form_control_stretches_only_if_it_should(flags, anchor):
    package = book_of(
        data() + '<legacyDrawing r:id="rId1"/>',
        parts={"xl/drawings/box.vml": CONTROL_BOX.format(flags=flags)},
        sheet_rels=[("vmlDrawing", "../drawings/box.vml")],
    )
    found = shift_package(package, 0, Shift(6, 2)).parts["xl/drawings/box.vml"].data.decode()
    assert f"<x:Anchor>{anchor}</x:Anchor>" in found
    assert "<x:FmlaLink>$B$11</x:FmlaLink>" in found


@pytest.mark.parametrize("kind", ["Note", "Drop"])
def test_a_box_that_reaches_the_end_of_the_sheet_stays_inside(kind):
    """Con una columna 16384, Excel da el libro por dañado (libro real, 2026-12-22)."""
    box = CONTROL_BOX.format(flags="<x:Row>3</x:Row><x:Column>3</x:Column>")
    box = box.replace("Drop", kind).replace("3, 2, 6, 5", "16383, 2, 1048575, 5")
    package = book_of(
        data() + '<legacyDrawing r:id="rId1"/>',
        parts={"xl/drawings/box.vml": box},
        sheet_rels=[("vmlDrawing", "../drawings/box.vml")],
    )
    for shift, anchor in (
        (Shift(1, 1, by_columns=True), "2, 2, 4, 3, 16383, 2, 1048575, 5"),
        (Shift(1, 1), "1, 2, 5, 3, 16383, 2, 1048575, 5"),
    ):
        found = shift_package(package, 0, shift).parts["xl/drawings/box.vml"].data.decode()
        assert f"<x:Anchor>{anchor}</x:Anchor>" in found


def test_a_control_of_the_sheet_follows_its_linked_cell():
    package = book_of(
        data() + '<mc:AlternateContent><mc:Choice Requires="x14"><controls><control shapeId="1">'
        '<controlPr linkedCell="B5" listFillRange="Hoja1!C1:C9"/></control></controls></mc:Choice>'
        "</mc:AlternateContent>"
    )
    found = body(shift_package(package, 0, Shift(3, 1)))
    assert 'linkedCell="B6" listFillRange="Hoja1!C1:C10"' in found


def test_a_new_sheet_moves_the_names_and_views_of_the_others():
    extra = (
        '<definedNames><definedName name="X" localSheetId="1">Hoja2!$A$1</definedName>'
        '<definedName name="Y" localSheetId="0">Hoja1!$A$1</definedName></definedNames>'
    )
    package = book_of(data(), data(), book_extra=extra)
    book = package.parts[WORKBOOK]
    views = b'<bookViews><workbookView firstSheet="0" activeTab="1"/></bookViews><sheets>'
    package.parts[WORKBOOK] = replace(book, data=book.data.replace(b"<sheets>", views))
    new = insert_sheet(package, 1)
    text = new.parts[WORKBOOK].data.decode()
    assert [sheet.name for sheet in read_workbook_info(new).sheets] == ["Hoja1", "Hoja3", "Hoja2"]
    assert 'name="X" localSheetId="2"' in text and 'name="Y" localSheetId="0"' in text
    assert 'activeTab="2"' in text and len(set(re.findall(r'sheetId="(\d)"', text))) == 3
    back = delete_sheet(new, 1)
    assert back.parts.keys() == package.parts.keys()
    assert back.parts[WORKBOOK].data == package.parts[WORKBOOK].data
    assert delete_sheet(new, 0).parts[WORKBOOK].data.count(b"definedName ") == 1


def test_a_sheet_is_not_added_or_removed_if_the_book_does_not_allow_it():
    with pytest.raises(EditError, match="al menos una hoja"):
        delete_sheet(book_of(data()), 0)
    package = book_of(data(), data())
    book = package.parts[WORKBOOK]
    locked = book.data.replace(b"<sheets>", b'<workbookProtection lockStructure="1"/><sheets>')
    package.parts[WORKBOOK] = replace(book, data=locked)
    for act in (insert_sheet, delete_sheet):
        with pytest.raises(EditError, match="protegido"):
            act(package, 0)
