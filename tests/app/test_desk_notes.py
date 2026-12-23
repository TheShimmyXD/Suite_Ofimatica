"""Las notas y los enlaces en el escritorio: lo que recibe la ventana, deshacer y guardar."""

from __future__ import annotations

import pytest

from app.desk import DeskError, WorkbookDesk
from app.desk_views import Spot
from app.workbooks import EditError, open_workbook
from domain.annotations.links import Link
from domain.sheets.references import Area
from domain.sheets.shifting import Shift
from paths import FIXTURES_DIR
from tests.app.test_desk_editing import desk_for, shown, write


@pytest.fixture
def desk(tmp_path):
    return desk_for("notes.xlsx", tmp_path)


def texts(desk: WorkbookDesk, sheet: int = 0) -> dict[tuple[int, int], str]:
    found = desk.annotations(sheet).notes
    return {(note.row, note.column): "".join(run.text for run in note.runs) for note in found}


def test_the_window_gets_each_note_with_its_box_and_letters(desk):
    first, merged, _, pinned = desk.annotations(0).notes
    assert (first.fill, first.size, first.always_shown) == ("#ffffe1", (144, 80), False)
    assert (first.start.column, first.start.right, first.end.row) == (3, 15, 5)
    assert [(run.family, run.size, run.bold) for run in first.runs] == [
        ("Tahoma", 12, True),
        ("Tahoma", 12, False),
    ]
    assert (merged.runs[1].color, merged.runs[1].italic) == ("#ff0000", True)
    # Un tramo que no dice su letra lleva la normal del libro: así lo pinta Excel 2024.
    assert (pinned.always_shown, pinned.runs[0].family) == (True, "Calibri")


def test_the_window_gets_where_each_link_goes(desk):
    links = {str(link.area): link for link in desk.annotations(0).links}
    assert (links["A14"].kind, links["A14"].tip) == ("web", "La página de ejemplo")
    assert (links["A15"].kind, links["A15"].address) == ("place", "'Hoja 3'!B5")
    assert (links["A19"].kind, links["A20"].address) == (
        "other",
        "https://example.com/manual#parte dos",
    )


def test_a_note_change_says_what_to_ask_again(desk):
    edited = desk.write_note(0, Spot(2, 2), "Otra")
    assert (edited.sheets, edited.sheet, str(edited.area)) == ([], 0, "B2")
    assert (edited.annotated, edited.resized, edited.book) == (True, False, None)
    assert (edited.state.unsaved, edited.state.can_undo) == (True, True)
    same = desk.write_note(0, Spot(2, 2), "Otra")
    assert (same.annotated, same.sheet) == (False, None)
    assert not write(desk, "F10", "1").annotated


def test_undo_mixes_notes_cells_and_lines(desk):
    before = texts(desk)
    write(desk, "F10", "1")
    desk.write_note(0, Spot(6, 6), "Nueva")
    desk.change_lines(0, Shift(1, 2))
    desk.remove_notes(0, Area(1, 1, 7, 9))
    assert texts(desk) == {(8, 6): "Nueva", (14, 3): "Siempre a la vista"}
    assert desk.undo().annotated
    assert desk.undo().book is not None
    assert texts(desk) == {**before, (6, 6): "Nueva"}
    edited = desk.undo()
    assert (edited.annotated, str(edited.area), texts(desk)) == (True, "F6", before)
    assert shown(desk, "F10") == "1"
    desk.undo()
    for _ in range(4):
        edited = desk.redo()
    assert (edited.annotated, edited.state.can_redo) == (True, False)
    assert texts(desk) == {(8, 6): "Nueva", (14, 3): "Siempre a la vista"}


def test_an_undone_note_leaves_nothing_to_save(desk):
    desk.write_note(1, Spot(6, 6), "La primera de su hoja")
    assert not desk.undo().state.unsaved
    assert desk.redo().state.unsaved


def test_a_note_is_saved_with_the_cells(desk, tmp_path):
    write(desk, "F10", "Hola")
    desk.write_note(0, Spot(6, 6), "Nueva")
    desk.save()
    desk.undo()
    assert texts(desk).get((6, 6)) is None
    assert desk.draft() is not None
    book = open_workbook(tmp_path / "notes.xlsx")
    assert book.sheet(0).cell(10, 6).value == "Hola"
    assert [note.text for note in book.annotations.of_sheet(0).notes][3] == "Nueva"


def test_the_author_signs_a_new_note(tmp_path):
    desk = WorkbookDesk(author="Ana")
    desk.open(FIXTURES_DIR / "notes.xlsx")
    assert desk.annotations(1).author == "Ana"
    desk.write_note(1, Spot(1, 1), "Ana:\nHola")
    note = desk.annotations(1).notes[0]
    assert (note.author, [run.bold for run in note.runs]) == ("Ana", [True, False])


def test_without_an_author_the_user_signs(monkeypatch):
    monkeypatch.setattr("app.desk.user_name", lambda: "Ana Ruiz")
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "notes.xlsx")
    assert desk.annotations(1).author == "Ana Ruiz"


@pytest.fixture
def opened(monkeypatch) -> list[str]:
    found = []
    monkeypatch.setattr("app.desk.open_address", lambda address: not found.append(address))
    return found


def test_only_the_shown_address_is_opened(desk, opened):
    desk.open_link(0, Spot(14, 1), "https://example.com/")
    desk.open_link(0, Spot(18, 2), "https://example.com/ruta?a=1&b=2")
    assert opened == ["https://example.com/", "https://example.com/ruta?a=1&b=2"]
    with pytest.raises(EditError, match="ya no es"):
        desk.open_link(0, Spot(14, 1), "https://example.com/otra")
    with pytest.raises(EditError, match="ya no es"):
        desk.open_link(0, Spot(1, 1), "https://example.com/")
    assert len(opened) == 2


@pytest.mark.parametrize(
    ("row", "address"), [(15, "'Hoja 3'!B5"), (19, "otro%20libro.xlsx"), (21, "Destino")]
)
def test_a_file_or_a_place_never_goes_to_the_system(desk, opened, row, address):
    with pytest.raises(EditError, match="solo abre"):
        desk.open_link(0, Spot(row, 1), address)
    assert opened == []


@pytest.mark.parametrize("target", ["file:///etc/passwd", "javascript:alert(1)", "http://a\n.com"])
def test_a_dangerous_address_is_not_opened(desk, opened, monkeypatch, target):
    links = (Link(Area(1, 1, 1, 1), target),)
    monkeypatch.setattr("app.annotations.read_links", lambda *_: links)
    with pytest.raises(EditError, match="solo abre"):
        desk.open_link(0, Spot(1, 1), target)
    assert opened == []


def test_without_a_program_it_is_said(desk, monkeypatch):
    monkeypatch.setattr("app.desk.open_address", lambda _: False)
    with pytest.raises(DeskError, match="no tiene con qué"):
        desk.open_link(0, Spot(14, 1), "https://example.com/")
