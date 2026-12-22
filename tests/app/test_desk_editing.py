"""Editar desde la ventana: lo tecleado, deshacer, rehacer y guardar."""

from __future__ import annotations

import shutil
from dataclasses import replace

import pytest

from app.desk import WorkbookDesk
from app.workbooks import EditError, open_workbook
from domain.sheets.cells import FormulaKind, RowFormat
from domain.sheets.references import Area
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from tests.app.test_workbooks import BOOKS


@pytest.fixture
def desk(tmp_path) -> WorkbookDesk:
    return desk_for("cells.xlsx", tmp_path)


def desk_for(name: str, folder) -> WorkbookDesk:
    path = folder / name
    shutil.copy(FIXTURES_DIR / name, path)
    desk = WorkbookDesk()
    desk.open(path)
    return desk


def shown(desk: WorkbookDesk, reference: str, sheet: int = 0) -> str:
    found = desk.cells(sheet, Area.parse(f"{reference}:{reference}"))
    return found[0].text if found else ""


def entry(desk: WorkbookDesk, reference: str) -> str:
    area = Area.parse(reference)
    return desk.entry(0, area.top, area.left).text


def write(desk: WorkbookDesk, reference: str, text: str):
    area = Area.parse(reference)
    return desk.edit(0, area.top, area.left, text)


def test_edit_recalculates_and_says_what_changed(desk):
    write(desk, "F10", "2,5")
    edited = write(desk, "G10", "=suma(F10;1)")
    assert (edited.sheets, edited.sheet, str(edited.area)) == ([0], 0, "G10")
    assert (edited.state.unsaved, edited.state.can_undo, edited.state.can_redo) == (
        True,
        True,
        False,
    )
    assert (shown(desk, "G10"), entry(desk, "G10")) == ("3,5", "=SUM(F10;1)")
    write(desk, "F10", "10")
    assert shown(desk, "G10") == "11"


def test_undo_and_redo_go_step_by_step(desk):
    write(desk, "F10", "1")
    write(desk, "F10", "2")
    write(desk, "G10", "=F10*2")
    desk.undo()
    assert shown(desk, "G10") == ""
    edited = desk.undo()
    assert (shown(desk, "F10"), str(edited.area)) == ("1", "F10")
    desk.redo()
    desk.redo()
    assert (shown(desk, "F10"), shown(desk, "G10")) == ("2", "4")
    desk.undo()
    # Un cambio nuevo olvida lo deshecho.
    assert not write(desk, "H10", "x").state.can_redo
    assert desk.redo().sheet is None


def test_undoing_everything_leaves_nothing_to_save(desk):
    before = read_workbook(desk._book.path)
    write(desk, "A1", "otro")
    write(desk, "J20", "5/3/2026")
    desk.clear(0, Area.parse("A1:C4"))
    for _ in range(3):
        state = desk.undo().state
    assert (state.unsaved, state.can_undo) == (False, False)
    desk.save()
    assert read_workbook(desk._book.path) == before


def test_undo_after_saving_is_a_change_to_save(desk):
    write(desk, "J20", "hola")
    desk.save()
    assert desk.undo().state.unsaved
    desk.save()
    sheet = open_workbook(desk._book.path).sheet(0)
    assert sheet.cell(20, 10) is None or sheet.cell(20, 10).value is None


def row_height(desk: WorkbookDesk, row: int) -> int:
    layout = desk.layout(0)
    found = [band.size for band in layout.row_bands if band.first <= row <= band.last]
    return found[0] if found else layout.row_size


def test_line_break_wraps_the_cell_and_grows_its_row(desk):
    size, before = row_height(desk, 12), desk._book.sheet(0).style_at(12, 6)
    edited = write(desk, "F12", "uno\ndos\ntres")
    style = desk.styles()[desk._book.sheet(0).style_at(12, 6)]
    assert (edited.resized, style.wrap, row_height(desk, 12)) == (True, True, 3 * size)
    assert entry(desk, "F12") == "uno\ndos\ntres"
    desk.save()
    again = open_workbook(desk._book.path)
    assert again.sheet(0) == desk._book.sheet(0)
    assert again.info.styles == desk._book.info.styles
    # De vuelta a una línea la celda sigue ajustada, como en Excel.
    assert write(desk, "F12", "uno").resized
    assert (row_height(desk, 12), write(desk, "F12", "dos").resized) == (size, False)
    for expected in (size, 3 * size, size):
        desk.undo()
        assert row_height(desk, 12) == expected
    assert desk._book.sheet(0).style_at(12, 6) == before
    desk.redo()
    assert row_height(desk, 12) == 3 * size


def test_undoing_a_line_break_leaves_nothing_to_save(desk):
    before = read_workbook(desk._book.path)
    write(desk, "A1", "uno\ndos")
    assert not desk.undo().state.unsaved
    desk.save()
    assert read_workbook(desk._book.path) == before


def test_a_row_with_its_own_height_does_not_grow(desk):
    formats = desk._book.sheet(0).row_formats
    formats[12] = RowFormat(height=60, is_fixed=True)
    formats[13] = RowFormat(hidden=True)
    assert not write(desk, "F12", "uno\ndos").resized
    assert not write(desk, "F13", "uno\ndos").resized
    assert row_height(desk, 12) == 80


def test_a_formula_with_a_line_break_is_not_wrapped(desk):
    before = desk._book.sheet(0).style_at(12, 6)
    assert not write(desk, "F12", "=1+\n1").resized
    assert (shown(desk, "F12"), desk._book.sheet(0).style_at(12, 6)) == ("2", before)


def test_wrapping_keeps_the_rest_of_the_format(tmp_path):
    """En un libro con toda clase de estilos, solo cambia el ajuste."""
    desk = desk_for("styles.xlsx", tmp_path)
    sheet, styles = desk._book.sheet(0), desk._book.info.styles
    count, looks = len(styles), {}
    for row, cells in list(sheet.rows.items()):
        for column, cell in list(cells.items()):
            if cell.style not in looks and cell.formula is None:
                try:
                    desk.edit(0, row, column, "a\nb")
                except EditError:
                    continue
                looks[cell.style] = sheet.style_at(row, column)
    assert len(desk._book.info.styles) > count
    desk.save()
    again = open_workbook(desk._book.path).info.styles
    assert again == desk._book.info.styles
    for old, new in looks.items():
        wrapped = replace(styles[old].alignment, wrap=True)
        assert again[new] == replace(styles[old], alignment=wrapped)


def test_same_text_is_not_an_edit(desk):
    for reference in ("A1", "B3", "C4", "Z9"):
        assert write(desk, reference, entry(desk, reference)).sheet is None
    assert not desk.current().state.unsaved


def test_date_and_percent_take_their_format_and_survive_saving(desk):
    bold = desk._book.sheet(0).style_at(1, 1)
    write(desk, "A1", "5/3/2026")
    write(desk, "F11", "10%")
    write(desk, "F12", "12%")
    assert (shown(desk, "A1"), shown(desk, "F11"), entry(desk, "A1")) == (
        "5/03/2026",
        "10%",
        "5/03/2026",
    )
    desk.save()
    again = open_workbook(desk._book.path)
    assert again.info.styles == desk._book.info.styles
    style = again.info.styles[again.sheet(0).style_at(1, 1)]
    assert (style.number_format_id, style.font) == (14, again.info.styles[bold].font)
    # El segundo porcentaje usa el estilo del primero.
    assert again.sheet(0).style_at(11, 6) == again.sheet(0).style_at(12, 6)


def test_rejected_edit_changes_nothing(desk):
    for text in ("=SUMA(", "=LARGO()", "=SUMA(A1,B1)"):
        with pytest.raises(EditError):
            write(desk, "F10", text)
    assert (shown(desk, "F10"), desk.current().state.can_undo) == ("", False)


def test_clear_is_all_or_nothing():
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "formulas.xlsx")
    sheet = desk._book.sheet(0)
    matrix = next(
        cell.formula.area
        for cells in sheet.rows.values()
        for cell in cells.values()
        if cell.formula and cell.formula.kind is FormulaKind.ARRAY and cell.formula.area
    )
    before = {(r, c): cell for r, c, cell in sheet.cells_in(Area(1, 1, 99, 99))}
    if (matrix.top, matrix.left) != (matrix.bottom, matrix.right):
        with pytest.raises(EditError, match="parte de la matriz"):
            desk.clear(0, Area(1, 1, matrix.bottom, matrix.right))
        assert {(r, c): cell for r, c, cell in sheet.cells_in(Area(1, 1, 99, 99))} == before
    assert not desk.current().state.can_undo


@pytest.mark.parametrize("source", BOOKS)
def test_every_kind_of_cell_can_be_undone(source):
    """Vaciar una celda de cada clase y deshacer deja la hoja con los mismos textos."""
    desk = WorkbookDesk()
    desk.open(source)
    book = desk._book
    index = max(range(len(book.info.sheets)), key=lambda i: len(book.sheet(i).rows))
    sheet, kinds = book.sheet(index), {}
    for row, cells in sheet.rows.items():
        for column, cell in cells.items():
            formula = cell.formula
            kind = (type(cell.value), formula and (formula.kind, bool(formula.text)))
            kinds.setdefault(kind, []).append((row, column))
    spots = [spot for found in kinds.values() for spot in found[:3]]
    before = {spot: desk.entry(index, *spot).text for spot in spots}
    done = 0
    for spot in spots:
        try:
            done += desk.edit(index, *spot, "").sheet is not None
        except EditError:
            continue
    for _ in range(done):
        desk.undo()
    different = sum(desk.entry(index, *spot).text != text for spot, text in before.items())
    assert (different, desk.current().state.can_undo) == (0, False)
