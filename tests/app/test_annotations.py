"""Notas en el libro abierto: ponerlas, cambiarlas, quitarlas, deshacer y guardar."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from app.annotations import Annotations
from app.book_content import BookContent
from domain.annotations.notes import MAX_TEXT, place_box
from domain.sheets.cells import RowFormat
from domain.sheets.display import column_pixels
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from paths import FIXTURES_DIR, SAMPLES_DIR
from services.files.workbook_files import WorkbookFileError, read_workbook
from services.ooxml.package import Package

WHOLE = Area(1, 1, 100, 100)


@pytest.fixture
def content() -> BookContent:
    return BookContent(read_workbook(FIXTURES_DIR / "notes.xlsx"))


@pytest.fixture
def notes(content) -> Annotations:
    return Annotations(content)


def texts(notes: Annotations, index: int = 0) -> dict[tuple[int, int], str]:
    return {(note.row, note.column): note.text for note in notes.of_sheet(index).notes}


def boxes_in_order(content: BookContent) -> list[bytes]:
    """La fila de cada caja, como van en el dibujo: la última queda encima."""
    name = next(name for name in content.package.parts if name.endswith(".vml"))
    return re.findall(rb"<x:Row>(\d+)</x:Row>", content.package.parts[name].data)


def saved_again(content: BookContent) -> None:
    """Como tras guardar con celdas editadas: otro paquete, con la hoja cambiada."""
    parts = dict(content.package.parts)
    name = content.info.sheets[0].part
    data = parts[name].data.replace(b"</sheetData>", b'<row r="900"/></sheetData>')
    assert data != parts[name].data
    parts[name] = replace(parts[name], data=data)
    content.mark_saved(Package(parts))


def test_a_changed_note_goes_back_and_forth(content, notes):
    before = content.package.parts
    change = notes.write(0, (2, 2), "Prueba:\nRevisar otra cifra")
    after = content.package.parts
    assert texts(notes)[2, 2] == "Prueba:\nRevisar otra cifra"
    # El nombre sigue en negrita: solo cambió su tramo.
    assert [run.font.bold for run in notes.of_sheet(0).notes[0].runs] == [True, False]
    notes.undo(change)
    assert content.package.parts == before
    assert texts(notes)[2, 2] == "Prueba:\nRevisar esta cifra"
    notes.redo(change)
    assert content.package.parts == after
    assert texts(notes)[2, 2] == "Prueba:\nRevisar otra cifra"


def test_a_new_note_has_the_name_in_bold_and_its_box_beside_the_cell(content, notes):
    change = notes.write(1, (6, 3), "Ana:\r\nHola", "Ana")
    note = notes.of_sheet(1).notes[0]
    assert (note.row, note.column, note.author, note.text) == (6, 3, "Ana", "Ana:\nHola")
    assert [(run.text, run.font.bold) for run in note.runs] == [("Ana:", True), ("\nHola", False)]
    assert note.box.corners[0].column == 4
    assert note.box.corners[0].row == 5
    notes.undo(change)
    assert notes.of_sheet(1).notes == ()
    assert content.package.parts == read_workbook(FIXTURES_DIR / "notes.xlsx").parts


def test_the_box_counts_the_real_size_of_its_rows(content, notes):
    sheet = content.sheet(1)
    sheet.rows_fit_font, sheet.default_row_height = False, 30.0
    sheet.default_column_width = 3.0
    sheet.row_formats[7] = RowFormat(height=15.0)
    sheet.row_formats[8] = RowFormat(hidden=True)
    notes.write(1, (6, 3), "Alta", "")
    rows, wide = {7: 20, 8: 0}, column_pixels(sheet, 4)
    expected = place_box(Area(6, 3, 6, 3), lambda row: rows.get(row, 40), lambda _: wide)
    assert notes.of_sheet(1).notes[0].box.corners == expected


def test_the_box_skips_the_rows_hidden_by_default(content, notes):
    sheet = content.sheet(1)
    sheet.rows_hidden_by_default = True
    sheet.row_formats.update({row: RowFormat(height=15.0) for row in (5, 6, 90, 91, 92, 93, 94)})
    notes.write(1, (6, 3), "Entre ocultas", "")
    start, end = notes.of_sheet(1).notes[0].box.corners
    assert (start.row, end.row) == (5, 92)


def test_a_covered_cell_uses_the_note_of_its_merged_one(notes):
    change = notes.write(0, (4, 8), "Con formato nuevo")
    assert str(change.area) == "G3:H4"
    assert texts(notes)[3, 7] == "Con formato nuevo"
    assert (4, 8) not in texts(notes)


def test_the_same_text_is_not_a_change(content, notes):
    package = content.package
    assert notes.write(0, (2, 2), "Prueba:\r\nRevisar esta cifra") is None
    assert notes.remove(0, Area(50, 1, 60, 9)) is None
    assert content.package is package


def test_all_the_notes_of_an_area_go_and_come_back(content, notes):
    before, seen = content.package.parts, notes.of_sheet(0)
    change = notes.remove(0, Area(1, 1, 5, 9))
    assert set(texts(notes)) == {(12, 3)}
    notes.undo(change)
    assert (content.package.parts, notes.of_sheet(0)) == (before, seen)


@pytest.mark.parametrize("area", [WHOLE, Area(1, 1, 5, 9), Area(5, 5, 5, 5)])
def test_undo_after_saving_writes_the_notes_again(content, notes, area):
    seen = notes.of_sheet(0)
    boxes = boxes_in_order(content)
    change = notes.remove(0, area)
    left = texts(notes)
    saved_again(content)
    notes.undo(change)
    assert notes.of_sheet(0) == seen
    # Lo guardado en medio sigue ahí: no volvió la hoja vieja.
    assert b'<row r="900"/>' in content.package.parts[content.info.sheets[0].part].data
    assert boxes_in_order(content) == boxes
    notes.redo(change)
    assert texts(notes) == left


def test_undo_leaves_the_book_byte_by_byte(content, notes):
    # Las partes son las mismas de antes, no otras iguales: nada se escribió de nuevo.
    before = dict(content.package.parts)
    notes.undo(notes.remove(0, WHOLE))
    assert all(content.package.parts[name] is part for name, part in before.items())


def test_what_was_read_is_of_the_current_package(content, notes):
    assert len(notes.of_sheet(0).notes) == 4
    other = BookContent(content.package)
    Annotations(other).remove(0, WHOLE)
    content.package = other.package
    assert notes.of_sheet(0).notes == ()


def test_a_change_leaves_the_other_sheets_alone(content, notes):
    name = content.info.sheets[2].part
    first = notes.write(0, (2, 2), "Uno")
    notes.write(2, (1, 1), "Dos")
    part = content.package.parts[name]
    # Deshacer una hoja no trae de vuelta la otra, aunque las dos cambien los tipos declarados.
    notes.undo(first)
    assert content.package.parts[name] == part
    assert texts(notes, 2) == {(1, 1): "Dos"}


def test_what_cannot_be_changed_is_said(content, notes, monkeypatch):
    with pytest.raises(EditError, match="32767"):
        notes.write(0, (2, 2), "a" * (MAX_TEXT + 1))
    monkeypatch.setattr("app.annotations.has_replies", lambda *_: True)
    with pytest.raises(EditError, match="respuestas"):
        notes.write(0, (2, 2), "Otra")
    with pytest.raises(EditError, match="respuestas"):
        notes.remove(0, WHOLE)
    assert len(notes.of_sheet(0).notes) == 4


def test_a_chart_sheet_has_no_notes(content, notes):
    sheets = content.info.sheets
    content.info = replace(content.info, sheets=(replace(sheets[0], has_cells=False), *sheets[1:]))
    assert notes.of_sheet(0).notes == ()
    with pytest.raises(EditError, match="gráfico"):
        notes.write(0, (1, 1), "Hola")


def test_a_broken_part_leaves_the_book_as_it_was(content, notes):
    name = "xl/comments1.xml"
    parts = dict(content.package.parts)
    parts[name] = replace(parts[name], data=b"<comments")
    content.package = package = Package(parts)
    with pytest.raises(WorkbookFileError, match="notas de Hoja1"):
        notes.write(0, (2, 2), "Otra")
    assert content.package is package


@pytest.mark.skipif(not SAMPLES_DIR.is_dir(), reason="sin libros de muestra")
def test_the_notes_of_the_samples_go_and_come_back():
    """Sin decir de qué libro ni qué nota: los mensajes de una prueba también se leen."""
    checked = 0
    for path in sorted(SAMPLES_DIR.glob("*.xls[xm]")):
        content = BookContent(read_workbook(path))
        notes = Annotations(content)
        for index in range(len(content.info.sheets)):
            seen = notes.of_sheet(index)
            if not seen.notes or seen.locked:
                continue
            before = content.package.parts
            change = notes.remove(index, Area(1, 1, 1_048_576, 16_384))
            is_empty = not notes.of_sheet(index).notes
            notes.undo(change)
            is_same = content.package.parts == before and notes.of_sheet(index) == seen
            assert is_empty and is_same, "una hoja no quedó igual"
            checked += 1
    assert checked
