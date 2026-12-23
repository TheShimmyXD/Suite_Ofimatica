"""Insertar y borrar filas, columnas y hojas en el libro abierto: resultados, deshacer y guardar."""

from __future__ import annotations

import re

import pytest

import app.structure as structure
from app.structure import add_sheet, change_lines, remove_sheet
from app.workbooks import EditError, WorkbookFileError, open_workbook
from domain.sheets.formatting import FormatChange
from domain.sheets.references import Area
from domain.sheets.shifting import Shift
from domain.sheets.workbook import Visibility
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from tests.app.test_desk_editing import desk_for, shown, write
from tests.fixtures.excel_copying import copying_summary
from tests.fixtures.structure_summary import summary
from tests.services.test_structure_lines import BANK, CASES, RX_ARRAY, SHEET_CASES, shift_of

RX_CELL = re.compile(r"^(Hoja\d+) ([A-Z]+\d+)$")
# Lo que el motor no da igual que Excel, con o sin filas nuevas (LIMITES.md).
KNOWN = {
    # Un nombre que une dos rangos: no se calcula y conserva el valor del archivo.
    ("structure", "=SUM(Titulos)"),
    # La intersección con un rango borrado: igual.
    ("structure", "=SUM(Hoja1!#REF! Hoja1!6:6)"),
    ("structure", "=SUM(#REF! #REF!)"),
    ("table", "=Tabla1[[#Totals],[Monto]]"),
}
# Con dos errores distintos en el rango, Excel da el de la primera columna que tiene uno.
KNOWN_CASES = {("Hoja1 filas 5 1 borrar", "Hoja2 A9")}


@pytest.fixture
def desk(tmp_path):
    return desk_for("structure.xlsx", tmp_path)


def results(found: dict[str, str]) -> dict[str, str]:
    """Las celdas con fórmula y las que reciben el resultado de una matriz, sin su formato."""
    cells = {place: text for place, text in found.items() if RX_CELL.match(place)}
    areas = [
        (place.split()[0], Area.parse(match[1]))
        for place, text in cells.items()
        if (match := RX_ARRAY.search(text))
    ]
    kept = {}
    for place, text in cells.items():
        sheet, spot = place.split()
        inside = any(s == sheet and area.overlaps(Area.parse(spot)) for s, area in areas)
        if " -> " in text or inside:
            kept[place] = re.sub(r" \[[^\]]*\]$", "", text)
    return kept


def result_of(text: str) -> str:
    """Sin la fórmula: su texto ya se compara con Excel en test_structure_lines."""
    return text.rpartition(" -> ")[2]


def changed(book, case):
    if " hojas " in case:
        index = int(case.split()[2]) - 1
        return (add_sheet if "insertar" in case else remove_sheet)(book, index)[0]
    return change_lines(book, *shift_of(case))[0]


@pytest.mark.parametrize(
    ("name", "case"),
    [(n, c) for n, c in CASES + SHEET_CASES if "error" not in BANK[n]["cases"][c]],
)
def test_every_result_is_the_one_excel_gives(name, case, tmp_path):
    book = changed(open_workbook(FIXTURES_DIR / f"{name}.xlsx"), case)
    book.save_as(tmp_path / "saved.xlsx")
    found = results(summary(read_workbook(tmp_path / "saved.xlsx")))
    wanted = {**BANK[name]["base"], **BANK[name]["cases"][case]}
    wanted = results({place: text for place, text in wanted.items() if text is not None})
    different = {
        place: (text, found.get(place))
        for place, text in wanted.items()
        if result_of(found.get(place, "falta")) != result_of(text)
        and (name, text.partition(" -> ")[0]) not in KNOWN
        and (case, place) not in KNOWN_CASES
    }
    assert not different


def test_undo_gives_back_the_same_book(desk):
    before = desk._book.current_package()
    edited = desk.change_lines(0, Shift(5, 2))
    assert (edited.sheet, str(edited.area)) == (0, "A5:XFD6")
    assert edited.state.unsaved and edited.book is not None
    edited = desk.undo()
    assert desk._book.current_package() is before
    assert not edited.state.unsaved and edited.state.can_redo


def test_edits_and_lines_are_undone_and_redone_in_order(desk):
    write(desk, "H1", "1")
    write(desk, "H2", "=H1*2")
    desk.change_lines(0, Shift(1, 1))
    assert (shown(desk, "H2"), shown(desk, "H3")) == ("1", "2")
    write(desk, "H2", "5")
    # Un estilo que no existía cuando entró la fila: rehacer lo tiene que encontrar.
    desk.format(0, Area.parse("H2"), FormatChange(bold=True, size=31))
    look = desk._book.sheet(0).cell(2, 8).style
    for _ in range(5):
        desk.undo()
    assert (shown(desk, "H1"), shown(desk, "H2")) == ("", "")
    for _ in range(5):
        edited = desk.redo()
    assert not edited.state.can_redo
    assert (shown(desk, "H2"), shown(desk, "H3")) == ("5", "10")
    assert desk._book.sheet(0).cell(2, 8).style == look
    assert desk._book.info.styles[look].font.size == 31


def test_saving_replaces_the_file_and_keeps_the_original_as_backup(desk, tmp_path):
    path = tmp_path / "structure.xlsx"
    original = path.read_bytes()
    desk.change_lines(0, Shift(5, 2, deletes=True))
    assert not desk.save().unsaved
    assert open_workbook(path).sheet(0).rows == desk._book.sheet(0).rows
    backups = [p for p in tmp_path.rglob("*") if p.is_file() and p != path]
    assert [p.read_bytes() == original for p in backups] == [True]
    # Deshacer tras guardar vuelve a dejar algo por guardar, y el disco se acepta.
    assert desk.undo().state.unsaved
    assert not desk.save().unsaved
    # El respaldo sigue siendo el del libro como se abrió, no el de un guardado posterior.
    assert [p.read_bytes() == original for p in tmp_path.rglob("*") if p in backups] == [True]
    assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 2


def test_a_change_that_is_refused_leaves_the_book_open(desk, monkeypatch):
    write(desk, "H1", "1")
    book = desk._book
    refused = next(c for n, c in CASES if n == "structure" and "error" in BANK[n]["cases"][c])
    with pytest.raises(EditError):
        desk.change_lines(*shift_of(refused))

    def fail(*_):
        raise WorkbookFileError("no se pudo calcular")

    monkeypatch.setattr("app.workbooks.load_calculation", fail)
    with pytest.raises(WorkbookFileError):
        desk.change_lines(0, Shift(1, 1))
    assert desk._book is book and shown(desk, "H1") == "1"
    assert desk._history.undone == [] and len(desk._history.done) == 1


@pytest.mark.parametrize(
    "shift", [Shift(0, 1), Shift(3, 0), Shift(1048576, 2), Shift(1, 16384, True, True)]
)
def test_lines_that_do_not_exist_are_refused(desk, shift):
    with pytest.raises(EditError):
        desk.change_lines(0, shift)


def test_sheets_change_the_tabs_and_come_back(desk):
    names = [tab.name for tab in desk.current().tabs]
    edited = desk.add_sheet(1)
    new = edited.book.tabs[1].name
    assert (edited.sheet, len(edited.book.tabs)) == (1, len(names) + 1)
    assert new not in names
    edited = desk.remove_sheet(1)
    assert (edited.sheet, [tab.name for tab in edited.book.tabs]) == (1, names)
    assert desk.undo().book.tabs[1].name == new
    assert [tab.name for tab in desk.undo().book.tabs] == names


def test_the_sheet_that_stays_in_view_is_a_visible_one(desk):
    sheets = desk._book.info.sheets
    last = max(i for i, sheet in enumerate(sheets) if sheet.visibility is Visibility.VISIBLE)
    edited = desk.remove_sheet(last)
    assert edited.sheet in [tab.index for tab in edited.book.tabs]


def test_only_the_last_books_are_remembered(desk, monkeypatch):
    monkeypatch.setattr(structure, "MAX_BOOKS", 2)
    write(desk, "H1", "1")
    for _ in range(3):
        desk.change_lines(0, Shift(1, 1))
    while desk._history.done:
        desk.undo()
    # Quedan dos inserciones por deshacer: la primera y lo escrito antes ya no se recuerdan.
    assert shown(desk, "H2") == "1"


def test_cut_cells_come_back_and_can_be_redone(tmp_path):
    path = tmp_path / "copying.xlsx"
    path.write_bytes((FIXTURES_DIR / "copying.xlsx").read_bytes())
    book = open_workbook(path)
    book.recalculate()
    before = copying_summary(book.current_package())
    cut, change = structure.cut_cells(book, 0, Area.parse("A2:B3"), 1, Area.parse("F2:F9"))
    assert (change.sheet, change.sheet_before) == (1, 0)
    assert (str(change.area), str(change.area_before)) == ("F2:G3", "A2:B3")
    assert cut.sheet(1).cell(2, 7).value == 20
    after = copying_summary(cut.current_package())
    back = structure.step_back(cut, change)
    assert copying_summary(back.current_package()) == before
    assert copying_summary(structure.step_forward(back, change).current_package()) == after


def test_cutting_onto_itself_changes_nothing():
    book = open_workbook(FIXTURES_DIR / "copying.xlsx")
    assert structure.cut_cells(book, 0, Area.parse("A2"), 0, Area.parse("A2")) == (book, None)


def test_what_does_not_fit_is_not_cut():
    book = open_workbook(FIXTURES_DIR / "copying.xlsx")
    with pytest.raises(EditError, match="no cabe"):
        structure.cut_cells(book, 0, Area.parse("A2:B3"), 0, Area.parse("XFD1"))


def test_the_row_of_a_wrapped_text_grows_where_it_lands():
    book = open_workbook(FIXTURES_DIR / "copying.xlsx")
    found, _ = structure.cut_cells(book, 0, Area.parse("G6"), 0, Area.parse("J20"))
    assert found.sheet(0).row_formats[20].height > 15
