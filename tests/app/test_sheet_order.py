"""Nombre, orden, copia, visibilidad y color de las hojas en el libro abierto."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.desk_views import DeskError
from app.structure import copy_sheet, move_sheet, paint_tab, rename_sheet, show_sheet
from app.workbooks import EditError, OpenWorkbook, open_workbook
from domain.sheets.workbook import Visibility
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from tests.app.test_desk_editing import desk_for, shown, write
from tests.app.test_structure import KNOWN, result_of, results
from tests.fixtures.sheets_summary import sheets_summary
from tests.services.test_sheet_changes import BANK, CASES

# Un nombre que suma en varias hojas no se calcula y conserva lo que trae el archivo (LIMITES.md).
NOT_CALCULATED = KNOWN | {("sheets", "=Varias")}


def names(book: OpenWorkbook) -> list[str]:
    return [sheet.name for sheet in book.info.sheets]


def step(book: OpenWorkbook, text: str) -> OpenWorkbook:
    """Un paso del banco: Hoja1 > mover > 3 la deja en el tercer puesto."""
    name, what, *more = text.split(" > ")
    index = names(book).index(name)
    if what == "nombre":
        return rename_sheet(book, index, more[0])[0]
    if what == "mover":
        place = int(more[0]) - 1
        return move_sheet(book, index, place + (place > index))[0]
    if what == "copiar":
        return copy_sheet(book, index)[0]
    if what in ("ocultar", "mostrar"):
        return show_sheet(book, index, what == "mostrar")[0]
    return paint_tab(book, index, None if more[0] == "ninguno" else more[0])[0]


@pytest.mark.parametrize(
    ("name", "case"), [(n, c) for n, c in CASES if "error" not in BANK[n]["cases"][c]]
)
def test_every_result_is_the_one_excel_gives(name, case, tmp_path):
    book = open_workbook(FIXTURES_DIR / f"{name}.xlsx")
    for text in case.split(" ;; "):
        book = step(book, text)
    book.save_as(tmp_path / "saved.xlsx")
    found = results(sheets_summary(read_workbook(tmp_path / "saved.xlsx")))
    wanted = {**BANK[name]["base"], **BANK[name]["cases"][case]}
    wanted = results({place: text for place, text in wanted.items() if text is not None})
    different = {
        place: (text, found.get(place))
        for place, text in wanted.items()
        if result_of(found.get(place, "falta")) != result_of(text)
        and (name, text.partition(" -> ")[0]) not in NOT_CALCULATED
    }
    assert not different


@pytest.fixture
def desk(tmp_path):
    return desk_for("sheets.xlsx", tmp_path)


def tabs(edited) -> list[str]:
    return [tab.name for tab in edited.book.tabs]


CHANGES = {
    "nombre": lambda desk: desk.rename_sheet(1, "Ventas 2025"),
    "mover": lambda desk: desk.move_sheet(1, 5),
    "copiar": lambda desk: desk.copy_sheet(1),
    "ocultar": lambda desk: desk.show_sheet(1, False),
    "color": lambda desk: desk.paint_tab(1, "1F4E79"),
}


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES)
def test_each_change_is_undone_and_redone(desk, change):
    before, opened = desk._book.current_package(), desk.current()
    edited = change(desk)
    after = desk._book.current_package()
    assert edited.state.unsaved and edited.book.tabs != opened.tabs
    undone = desk.undo()
    assert desk._book.current_package() is before
    # Vuelve a la vista la hoja que se cambió.
    assert (undone.sheet, undone.book.tabs, undone.state.unsaved) == (1, opened.tabs, False)
    redone = desk.redo()
    assert desk._book.current_package().parts == after.parts
    assert (redone.sheet, redone.book.tabs) == (edited.sheet, edited.book.tabs)


def test_the_sheet_that_changed_is_the_one_in_view(desk):
    edited = desk.move_sheet(0, 3)
    assert (edited.sheet, tabs(edited)[:4]) == (2, ["Hoja2", "Hoja3", "Hoja1", "Hoja4"])
    edited = desk.move_sheet(2, 0)
    assert (edited.sheet, tabs(edited)[:2]) == (0, ["Hoja1", "Hoja2"])
    edited = desk.copy_sheet(0)
    assert (edited.sheet, tabs(edited)[:2]) == (1, ["Hoja1", "Hoja1 (2)"])


def test_a_hidden_sheet_leaves_the_tabs_and_can_come_back(desk):
    edited = desk.show_sheet(1, False)
    assert (edited.sheet, "Hoja2" in tabs(edited)) == (2, False)
    assert [(tab.index, tab.name) for tab in edited.book.hidden] == [(1, "Hoja2")]
    edited = desk.show_sheet(1, True)
    assert (edited.sheet, tabs(edited)[1], edited.book.hidden) == (1, "Hoja2", [])
    # Al ocultar la última, queda la anterior.
    assert desk.show_sheet(4, False).sheet == 3
    for index in (0, 1, 2):
        desk.show_sheet(index, False)
    with pytest.raises(EditError):
        desk.show_sheet(3, False)


def test_a_sheet_that_only_macros_can_show_is_not_offered(desk):
    sheets = desk._book.info.sheets
    deep = replace(sheets[1], visibility=Visibility.VERY_HIDDEN)
    desk._book._content.info = replace(desk._book.info, sheets=(sheets[0], deep, *sheets[2:]))
    book = desk.current()
    assert ([tab.index for tab in book.tabs], book.hidden) == ([0, 2, 3, 4], [])


def test_what_leaves_all_the_same_is_not_a_change(desk):
    same = [
        desk.rename_sheet(1, "Hoja2"),
        desk.move_sheet(1, 1),
        desk.move_sheet(1, 2),
        desk.show_sheet(1, True),
    ]
    assert [(edited.book, edited.state.can_undo) for edited in same] == [(None, False)] * 4


def test_the_tab_has_the_color_of_the_file(desk):
    assert [tab.color for tab in desk.current().tabs].count("#ff0000") == 1
    assert desk.paint_tab(0, "00B050").book.tabs[0].color == "#00b050"
    assert desk.paint_tab(0, None).book.tabs[0].color is None
    with pytest.raises(EditError):
        desk.paint_tab(0, "verde")


def test_what_was_typed_stays_with_its_sheet(desk):
    write(desk, "H1", "7")
    desk.move_sheet(0, 5)
    assert shown(desk, "H1", 4) == "7"
    edited = desk.undo()
    assert (edited.sheet, shown(desk, "H1")) == (0, "7")
    desk.undo()
    assert shown(desk, "H1") == ""


def test_a_name_excel_refuses_changes_nothing(desk):
    book = desk._book
    for name in ("", "a/b", "Hoja3", "x" * 32):
        with pytest.raises(EditError):
            desk.rename_sheet(1, name)
    with pytest.raises(DeskError):
        desk.move_sheet(1, 6)
    assert desk._book is book and not desk._history.done
