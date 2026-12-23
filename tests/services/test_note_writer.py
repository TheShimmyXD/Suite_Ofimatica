"""Notas: se leen como las ve Excel, y ponerlas o quitarlas deja el resto del libro igual."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from domain.annotations.notes import place_box
from domain.sheets.references import Area
from paths import FIXTURES_DIR, SAMPLES_DIR
from services.files.workbook_files import read_workbook
from services.ooxml.annotation_reader import has_replies, read_links, read_notes
from services.ooxml.note_writer import put_note, take_note
from services.ooxml.package import CONTENT_TYPES, Package, Part
from services.ooxml.saved_note import new_note, with_text
from services.ooxml.workbook_reader import read_workbook_info
from tests.fixtures.xlsx_package import Book, build_parts

FIRST = "xl/worksheets/sheet1.xml"
SECOND = "xl/worksheets/sheet2.xml"
NOTES = "xl/comments1.xml"
BOXES = "xl/drawings/vmlDrawing1.vml"
CORNERS = place_box(Area(3, 2, 3, 2), lambda _: 20, lambda _: 80)


@pytest.fixture
def book() -> Package:
    return read_workbook(FIXTURES_DIR / "notes.xlsx")


def data_of(package: Package) -> dict[str, bytes]:
    return {name: part.data for name, part in package.parts.items()}


def changed(before: Package, after: Package) -> set[str]:
    one, other = data_of(before), data_of(after)
    return {name for name in one | other if one.get(name) != other.get(name)}


def text_at(package: Package, sheet: str, spot: tuple[int, int]) -> str | None:
    found = {(note.row, note.column): note.text for note in read_notes(package, sheet)}
    return found.get(spot)


def test_notes_are_read_as_excel_sees_them(book):
    notes = {(note.row, note.column): note for note in read_notes(book, FIRST)}
    assert set(notes) == {(2, 2), (5, 5), (3, 7), (12, 3)}
    title, body = notes[2, 2].runs
    assert (title.text, title.font.bold) == ("Prueba:", True)
    assert (body.text, body.font.bold, body.font.name) == ("\nRevisar esta cifra", False, "Tahoma")
    assert notes[2, 2].author == "Prueba"
    assert [spot for spot, note in notes.items() if note.box.always_shown] == [(12, 3)]
    assert notes[3, 7].box.fill == "#ddebf7"
    # Con nombre y número, "infoBackground [80]".
    assert notes[2, 2].box.fill == "#ffffe1"
    start, end = notes[2, 2].box.corners
    assert (start.column, start.right, start.row, start.down) == (3, 15, 1, 10)
    assert (end.column, end.right, end.row, end.down) == (5, 15, 5, 9)


def test_a_box_without_an_anchor_says_its_size(book):
    data = re.sub(rb"<x:Anchor>[^<]*</x:Anchor>", b"", book.parts[BOXES].data)
    data = data.replace(b"width:108pt;height:60pt", b"width:144px;height:79px")
    book.parts[BOXES] = replace(book.parts[BOXES], data=data)
    note = read_notes(book, FIRST)[0]
    assert note.box.corners is None
    assert note.box.size == (144, 79)


def test_a_broken_drawing_does_not_hide_the_notes(book):
    book.parts[BOXES] = replace(book.parts[BOXES], data=b"<xml><br></xml>")
    assert [note.box for note in read_notes(book, FIRST)] == [None] * 4


def test_links_are_read_as_excel_sees_them(book):
    found = {str(link.area): link for link in read_links(book, FIRST)}
    assert found["A14"].target == "https://example.com/"
    assert found["A14"].tip == "La página de ejemplo"
    assert (found["A15"].target, found["A15"].place) == ("", "'Hoja 3'!B5")
    assert found["A17:B18"].address == "https://example.com/ruta?a=1&b=2"
    assert found["A20"].address == "https://example.com/manual#parte dos"
    assert len(found) == 8
    assert read_links(book, SECOND) == ()


def test_a_text_changes_only_its_own_run(book):
    note = take_note(book, FIRST, (2, 2))
    after = put_note(book, FIRST, (2, 2), with_text(note, "Prueba:\nRevisar esta <cifra> & más"))
    assert changed(book, after) == {NOTES}
    assert text_at(after, FIRST, (2, 2)) == "Prueba:\nRevisar esta <cifra> & más"
    old = re.search(rb"<comment ref=\"B2\".*?</comment>", book.parts[NOTES].data, re.DOTALL)[0]
    new = re.search(rb"<comment ref=\"B2\".*?</comment>", after.parts[NOTES].data, re.DOTALL)[0]
    assert old.partition(b"cifra")[0] == new.partition(b"&lt;cifra")[0]


@pytest.mark.parametrize("text", ["", "_x0041_ y \x01", " dos  espacios \n", "otro"])
def test_any_text_comes_back_the_same(book, text):
    for spot in ((2, 2), (12, 3), (3, 7)):
        after = put_note(book, FIRST, spot, with_text(take_note(book, FIRST, spot), text))
        assert text_at(after, FIRST, spot) == text
        assert take_note(after, FIRST, spot).text == text


def test_an_emptied_note_can_be_written_again(book):
    emptied = with_text(take_note(book, FIRST, (3, 7)), "")
    after = put_note(book, FIRST, (3, 7), with_text(emptied, "de nuevo"))
    assert text_at(after, FIRST, (3, 7)) == "de nuevo"


@pytest.mark.parametrize("spot", [(2, 2), (5, 5), (3, 7), (12, 3)])
def test_a_deleted_note_comes_back_byte_by_byte(book, spot):
    note = take_note(book, FIRST, spot)
    without = put_note(book, FIRST, spot, None)
    assert take_note(without, FIRST, spot) is None
    assert changed(book, without) == {NOTES, BOXES}
    assert len(read_notes(without, FIRST)) == 3
    assert data_of(put_note(without, FIRST, spot, note)) == data_of(book)


def test_without_notes_their_parts_go_away(book):
    after = book
    for spot in ((2, 2), (5, 5), (3, 7), (12, 3)):
        after = put_note(after, FIRST, spot, None)
    assert {NOTES, BOXES} <= changed(book, after)
    assert NOTES not in after.parts and BOXES not in after.parts
    assert b"legacyDrawing" not in after.parts[FIRST].data
    assert b"comments" not in after.parts[CONTENT_TYPES].data
    relations = after.parts["xl/worksheets/_rels/sheet1.xml.rels"].data
    assert b"comments" not in relations and b"vmlDrawing" not in relations
    assert read_links(after, FIRST) == read_links(book, FIRST)


def test_the_first_note_of_a_sheet_makes_its_parts(book):
    after = put_note(book, SECOND, (3, 2), new_note("Ana", "hola", CORNERS))
    assert changed(book, after) == {
        SECOND,
        "xl/worksheets/_rels/sheet2.xml.rels",
        "xl/comments2.xml",
        "xl/drawings/vmlDrawing2.vml",
        CONTENT_TYPES,
    }
    (note,) = read_notes(after, SECOND)
    assert (note.row, note.column, note.author, note.text) == (3, 2, "Ana", "Ana:\nhola")
    assert [run.font.bold for run in note.runs] == [True, False]
    assert note.box.corners == CORNERS
    assert note.box.fill == "#ffffe1" and not note.box.always_shown
    boxes = after.parts["xl/drawings/vmlDrawing2.vml"].data
    # El bloque 1 es del dibujo de la otra hoja.
    assert b'data="2"' in boxes and b'id="_x0000_s2049"' in boxes
    # Al quitarla solo queda la declaración de la extensión, que ya estaba.
    assert data_of(put_note(after, SECOND, (3, 2), None)) == data_of(book)


def test_notes_go_by_rows_and_their_boxes_at_the_end(book):
    after = put_note(book, FIRST, (3, 4), new_note("", "sin nombre", CORNERS))
    places = re.findall(rb'<comment ref="(\w+)"', after.parts[NOTES].data)
    assert places == [b"B2", b"D3", b"G3", b"E5", b"C12"]
    assert re.findall(rb"_x0000_s(\d+)\"", after.parts[BOXES].data)[-1] == b"1029"
    assert text_at(after, FIRST, (3, 4)) == "sin nombre"
    authors = re.findall(rb"<author>([^<]*)</author>|<author/>", after.parts[NOTES].data)
    assert authors == [b"Prueba", b""]


def test_a_new_note_replaces_the_one_in_its_cell(book):
    after = put_note(book, FIRST, (2, 2), new_note("Ana", "otra", CORNERS))
    assert text_at(after, FIRST, (2, 2)) == "Ana:\notra"
    assert len(read_notes(after, FIRST)) == 4


def test_the_mark_of_the_sheet_goes_before_the_tables():
    book = Book(["<sheetData/><picture/><tableParts/>"])
    parts = build_parts(book)
    package = Package({name: Part(d, (2026, 1, 1, 0, 0, 0), 8) for name, d in parts.items()})
    after = put_note(package, FIRST, (1, 1), new_note("", "x", CORNERS))
    sheet = after.parts[FIRST].data
    assert b'<sheetData/><legacyDrawing r:id="rId2"/><picture/>' in sheet.replace(b"rId1", b"rId2")
    assert after.parts[CONTENT_TYPES].data.count(b'"vml"') == 1


def test_a_sheet_that_names_things_its_own_way(book):
    """Una hoja con prefijo, sin el de las relaciones y sin la extensión del dibujo declarada."""
    main = b"http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    text = b'<x:worksheet xmlns:x="%s"><x:sheetData ></x:sheetData></x:worksheet>' % main
    book.parts[SECOND] = replace(book.parts[SECOND], data=text)
    types = book.parts[CONTENT_TYPES]
    book.parts[CONTENT_TYPES] = replace(
        types, data=re.sub(rb'<Default Extension="vml"[^>]*>', b"", types.data)
    )
    after = put_note(book, SECOND, (1, 1), new_note("", "x", CORNERS))
    assert b"<x:legacyDrawing xmlns:r=" in after.parts[SECOND].data
    assert text_at(after, SECOND, (1, 1)) == "x"
    assert read_notes(after, SECOND)[0].box is not None
    assert after.parts[CONTENT_TYPES].data.count(b'Extension="vml"') == 1


def test_a_note_keeps_its_meaning_in_a_part_with_other_prefixes(book):
    """La caja de openpyxl usa ns0, ns1 y ns2: en el dibujo de otra hoja hay que declararlos."""
    renamed = book.parts[BOXES].data
    for old, new in ((b"v:", b"n1:"), (b"o:", b"n2:"), (b"x:", b"n3:")):
        renamed = re.sub(rb"(?<=[<\s/])" + old, new, renamed)
        renamed = renamed.replace(b"xmlns:" + old[:1], b"xmlns:" + new[:2])
    other = Package(dict(book.parts))
    other.parts[BOXES] = replace(book.parts[BOXES], data=renamed)
    assert read_notes(other, FIRST) == read_notes(book, FIRST)
    after = put_note(book, SECOND, (4, 4), take_note(other, FIRST, (3, 7)))
    (note,) = read_notes(after, SECOND)
    assert (note.row, note.column) == (4, 4)
    assert note.box.fill == "#ddebf7"


def test_a_full_block_of_shapes_takes_another(book):
    data = book.parts[BOXES].data.replace(b"_x0000_s1028", b"_x0000_s2047")
    book.parts[BOXES] = replace(book.parts[BOXES], data=data)
    after = put_note(book, FIRST, (20, 1), new_note("", "x", CORNERS))
    boxes = after.parts[BOXES].data
    assert b'data="1,2"' in boxes and b'id="_x0000_s2049"' in boxes


def with_data(package: Package, name: str, old: bytes, new: bytes) -> None:
    data = package.parts[name].data
    assert old in data
    package.parts[name] = replace(package.parts[name], data=data.replace(old, new))


def test_an_author_goes_away_with_his_last_note(book):
    after = put_note(book, FIRST, (30, 1), new_note("Ana", "x", CORNERS))
    assert b"<author>Ana</author>" in after.parts[NOTES].data
    assert data_of(put_note(after, FIRST, (30, 1), None)) == data_of(book)


def test_a_copied_note_gets_its_own_shape(book):
    after = put_note(book, FIRST, (30, 1), take_note(book, FIRST, (5, 5)))
    ids = re.findall(rb"<v:shape id=\"(\w+)\"", after.parts[BOXES].data)
    assert len(ids) == len(set(ids)) == 5


def test_a_revision_mark_does_not_go_to_a_part_that_does_not_declare_it(book):
    names = b' xmlns:xr="http://schemas.microsoft.com/office/spreadsheetml/2014/revision"><authors>'
    with_data(book, NOTES, b"><authors>", names)
    with_data(book, NOTES, b'ref="B2"', b'ref="B2" xr:uid="{00000000-0006-0000-0000-000001000000}"')
    note = take_note(book, FIRST, (2, 2))
    after = put_note(book, SECOND, (1, 1), note)
    assert b"uid" not in after.parts["xl/comments2.xml"].data
    assert text_at(after, SECOND, (1, 1)) == note.text
    # En la suya se queda.
    assert put_note(book, FIRST, (2, 2), note).parts[NOTES].data == book.parts[NOTES].data


def test_the_kind_of_box_is_declared_once(book):
    after = put_note(book, FIRST, (30, 1), new_note("", "x", CORNERS))
    assert after.parts[BOXES].data.count(b"<v:shapetype ") == 1
    with_data(book, BOXES, b'<v:shapetype id="_x0000_t202"', b'<v:shapetype id="_x0000_t201"')
    after = put_note(book, FIRST, (30, 1), new_note("", "x", CORNERS))
    assert b'<v:shapetype id="_x0000_t202"' in after.parts[BOXES].data


def test_spaces_at_the_ends_are_kept(book):
    with_data(book, NOTES, b'<t xml:space="preserve">Siempre', b"<t>Siempre")
    note = with_text(take_note(book, FIRST, (12, 3)), " dos ")
    after = put_note(book, FIRST, (12, 3), note)
    assert b'<t xml:space="preserve"> dos </t>' in after.parts[NOTES].data


def test_a_box_marked_as_not_visible_waits_for_the_mouse(book):
    with_data(book, BOXES, b"<x:Visible/>", b"<x:Visible>False</x:Visible>")
    assert not any(note.box.always_shown for note in read_notes(book, FIRST))


@pytest.mark.parametrize(
    ("written", "color"),
    [(b"#fe0", "#ffee00"), (b"#DDEBF7", "#ddebf7"), (b"white", "#ffffff"), (b"raro", "#ffffe1")],
)
def test_colors_of_the_old_drawing(book, written, color):
    with_data(book, BOXES, b'fillcolor="#ddebf7"', b'fillcolor="%s"' % written)
    fills = {(note.row, note.column): note.box.fill for note in read_notes(book, FIRST)}
    assert fills[3, 7] == color


def test_the_size_is_read_in_points_too(book):
    assert read_notes(book, FIRST)[0].box.size == (144, 80)


def test_the_pictures_of_the_header_are_not_the_boxes(book):
    """Su dibujo es de la misma clase de parte, y aquí va antes que el de las notas."""
    header = "xl/drawings/vmlDrawing9.vml"
    book.parts[header] = replace(book.parts[BOXES], data=b"<xml/>")
    link = (
        b'<Relationship Id="rId50" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        b'relationships/vmlDrawing" Target="../drawings/vmlDrawing9.vml"/><Relationship Id="rId1"'
    )
    with_data(book, "xl/worksheets/_rels/sheet1.xml.rels", b'<Relationship Id="rId1"', link)
    with_data(
        book,
        FIRST,
        b'<legacyDrawing r:id="rId1"/>',
        b'<legacyDrawing r:id="rId1"/><legacyDrawingHF r:id="rId50"/>',
    )
    assert all(note.box for note in read_notes(book, FIRST))


def test_comments_with_replies_are_told_apart(book):
    assert not has_replies(book, FIRST)
    name = "xl/worksheets/_rels/sheet1.xml.rels"
    kind = b"http://schemas.microsoft.com/office/2017/10/relationships/threadedComment"
    link = b'<Relationship Id="rId99" Type="%s" Target="../threadedComments/t.xml"/>' % kind
    data = book.parts[name].data.replace(b"</Relationships>", link + b"</Relationships>")
    book.parts[name] = replace(book.parts[name], data=data)
    assert has_replies(book, FIRST)


@pytest.mark.skipif(not SAMPLES_DIR.is_dir(), reason="sin libros de muestra")
def test_every_note_of_the_samples_goes_and_comes_back():
    """Solo cuenta: ni el nombre de una hoja ni lo que dice una nota salen de aquí."""
    count = failed = 0
    for path in sorted(SAMPLES_DIR.glob("*.xls[xm]")):
        package = read_workbook(path)
        original = data_of(package)
        for sheet in read_workbook_info(package).sheets:
            for note in read_notes(package, sheet.part) if sheet.has_cells else ():
                spot = (note.row, note.column)
                saved = take_note(package, sheet.part, spot)
                without = put_note(package, sheet.part, spot, None)
                # La última de su hoja se lleva las partes: vuelve, pero en partes nuevas.
                if len(read_notes(package, sheet.part)) > 1:
                    back = data_of(put_note(without, sheet.part, spot, saved))
                    failed += back != original
                count += 1
    assert (failed, count > 0) == (0, True)
