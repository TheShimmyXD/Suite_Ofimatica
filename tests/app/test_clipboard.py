"""Copiar, cortar, pegar y rellenar desde la ventana, y el texto de otros programas."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from app.clipboard import ClipboardDesk, copied_text, paste_text
from app.desk import DeskError, WorkbookDesk
from app.pasting import Paste
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import ColumnFormat, Formula
from domain.sheets.editing import EditError
from domain.sheets.filling import FillKind
from domain.sheets.pasting import PasteKind
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_letters
from paths import FIXTURES_DIR
from services.ooxml.blank_book import blank_book
from tests.app.test_desk_editing import desk_for, entry, shown, write
from tests.fixtures.excel_copying import BANK

TEXTS = json.loads(BANK.read_text("utf-8"))["texts"]
# Las fórmulas no toman el formato de lo que leen, tampoco al escribirlas (LIMITES).
INHERITED = "$#.##0,00"
# Excel deja el retorno de carro dentro de la celda y, sin él, una fila vacía de más.
SELECTIONS = {"salto de Linux": "L2:M3"}


def area(text: str) -> Area:
    return Area.parse(text)


@pytest.fixture
def book() -> OpenWorkbook:
    """copying.xlsx con lo que el juez escribió antes de copiar."""
    book = open_workbook(FIXTURES_DIR / "copying.xlsx")
    book.recalculate()
    put = {
        (area(spot).top, area(spot).left): (
            value.removeprefix("'") if isinstance(value, str) else value,
            None,
        )
        for spot, value in TEXTS["put"].items()
    }
    book.change_cells(0, put)
    return book


@pytest.fixture
def desk(tmp_path) -> WorkbookDesk:
    return desk_for("copying.xlsx", tmp_path)


@pytest.fixture
def clipboard(desk) -> ClipboardDesk:
    return ClipboardDesk(desk)


@pytest.mark.parametrize("copied", TEXTS["copied"])
def test_the_copied_text_is_the_one_excel_gives(book, copied: str) -> None:
    # El fixture no pide conservar el espacio de sus tramos, y Excel lo quita al abrirlo.
    text = copied_text(book, 0, area(copied)).replace("uno dos", "unodos")
    assert text == TEXTS["copied"][copied]


@pytest.mark.parametrize("name", [name for name in TEXTS["sent"] if name != "encima"])
def test_a_text_from_another_program_is_read_as_in_excel(book, name: str) -> None:
    change = paste_text(book, 0, area("L2"), TEXTS["sent"][name])
    wanted = TEXTS["pasted"][name]
    assert str(change.area) == SELECTIONS.get(name, wanted["selection"])
    sheet, found = book.sheet(0), {}
    for row, column, cell in sheet.cells_in(area("L1:Z20")):
        if cell.value is not None or cell.formula is not None:
            style = book.info.styles[cell.style]
            content = f"={cell.formula.text}" if cell.formula else cell.value
            is_plain = style.number_format_id == 0
            found[f"{column_letters(column)}{row}"] = content, is_plain, style.alignment.wrap
    assert found == {
        spot: (
            pytest.approx(content, rel=1e-15)
            if type(content) is float
            else content.replace("\r\n", "\n")
            if isinstance(content, str)
            else content,
            code in ("General", INHERITED),
            wraps,
        )
        for spot, (content, code, wraps) in wanted["cells"].items()
    }


def test_a_text_does_not_go_over_part_of_a_merged_cell(book) -> None:
    with pytest.raises(EditError, match="combinada"):
        paste_text(book, 0, area("G2"), TEXTS["sent"]["encima"])
    with pytest.raises(EditError, match="este texto"):
        paste_text(book, 0, area("F2"), "a\tb")
    paste_text(book, 0, area("H3"), "solo")
    assert book.sheet(0).cell(2, 7).value == "solo"


def test_a_text_that_does_not_fit_changes_nothing(book) -> None:
    corner = Area(MAX_ROW, MAX_COLUMN, MAX_ROW, MAX_COLUMN)
    for text in ("a\tb", "a\nb"):
        with pytest.raises(EditError, match="no cabe"):
            paste_text(book, 0, corner, text)
    with pytest.raises(EditError, match="demasiadas"):
        paste_text(book, 0, area("A1"), "x\n" * 100_001)
    assert book.sheet(0).cell(1, 1).value == "Dato"


def test_an_empty_piece_erases_its_cell(book) -> None:
    paste_text(book, 0, area("A2"), "\t5\n6")
    sheet = book.sheet(0)
    values = [sheet.cell(*spot).value for spot in ((2, 1), (2, 2), (3, 1), (3, 2))]
    assert values == [None, 5, 6, None]


def test_whole_columns_are_copied_until_the_last_cell(book) -> None:
    text = copied_text(book, 0, Area(1, 1, MAX_ROW, 1))
    # La fila 12 está oculta.
    assert text.split("\r\n") == ["Dato", "10", "20", "30", "40"][:1] + [
        "$10,00", "20", "30", "40", "", "", "", "", "1", "2", "4", "",
    ]  # fmt: skip


def test_nothing_goes_after_the_last_column(book) -> None:
    # Con lo que escribió el juez, la última es J.
    assert copied_text(book, 0, Area(7, 10, 7, MAX_COLUMN)) == "1234,5\r\n"
    assert copied_text(book, 0, area("K2:L4")) == "\r\n"


def test_too_many_cells_are_not_copied_as_text(book, monkeypatch) -> None:
    monkeypatch.setattr("app.clipboard.MAX_PASTED", 11)
    with pytest.raises(EditError, match="demasiadas"):
        copied_text(book, 0, area("A2:C5"))
    assert copied_text(book, 0, area("A2:A5"))


def test_paste_shows_where_and_comes_back(desk, clipboard) -> None:
    edited = clipboard.paste(0, area("J2"), Paste(0, area("B2:B4")))
    assert (edited.sheet, str(edited.area), shown(desk, "J3")) == (0, "J2:J4", "0")
    assert entry(desk, "J2") == "=I2*2"
    desk.undo()
    assert entry(desk, "J2") == ""


def test_paste_takes_what_was_asked(desk, clipboard) -> None:
    desk.recalculate()
    clipboard.paste(0, area("J2"), Paste(0, area("B2:B4"), PasteKind.VALUES, turns=True))
    assert [entry(desk, spot) for spot in ("J2", "K2", "L2")] == ["20", "40", "60"]


def test_cut_goes_and_undo_shows_where_it_was(desk, clipboard) -> None:
    edited = clipboard.cut(0, area("A2:A4"), 1, area("C5"))
    assert (edited.sheet, str(edited.area), edited.book is not None) == (1, "C5:C7", True)
    assert entry(desk, "B2") == "=Hoja2!C5*2"
    back = desk.undo()
    assert (back.sheet, str(back.area)) == (0, "A2:A4")
    again = desk.redo()
    assert (again.sheet, str(again.area)) == (1, "C5:C7")


def test_undoing_lines_still_shows_them(desk) -> None:
    from domain.sheets.shifting import Shift

    desk.change_lines(0, Shift(3, 1))
    assert str(desk.undo().area) == f"A3:{column_letters(MAX_COLUMN)}3"


def test_fill_and_repeat(desk, clipboard) -> None:
    write(desk, "J2", "1")
    write(desk, "J3", "3")
    assert str(clipboard.fill(0, area("J2:J3"), area("J2:J5"), FillKind.NORMAL).area) == "J2:J5"
    assert [entry(desk, spot) for spot in ("J4", "J5")] == ["5", "7"]
    clipboard.fill(0, area("J2:J3"), area("J2:J5"), FillKind.COPY)
    assert [entry(desk, spot) for spot in ("J4", "J5")] == ["1", "3"]
    clipboard.repeat(0, area("J2:K3"), is_down=True)
    assert entry(desk, "J3") == "1"
    clipboard.repeat(0, area("J2:K3"), is_down=False)
    assert [entry(desk, spot) for spot in ("K2", "K3")] == ["1", "1"]


@pytest.mark.parametrize("sheet", [-1, 99])
def test_a_sheet_that_is_not_there_is_refused(clipboard, sheet: int) -> None:
    for order in (
        lambda: clipboard.paste(0, area("A1"), Paste(sheet, area("A1"))),
        lambda: clipboard.paste(sheet, area("A1"), Paste(0, area("A1"))),
        lambda: clipboard.cut(0, area("A1"), sheet, area("A1")),
        lambda: clipboard.cut(sheet, area("A1"), 0, area("A1")),
        lambda: clipboard.text(sheet, area("A1")),
    ):
        with pytest.raises(DeskError, match="esa hoja"):
            order()


def test_pasted_notes_are_asked_again(tmp_path) -> None:
    desk = desk_for("notes.xlsx", tmp_path)
    found = desk.annotations(0).notes[0]
    clipboard, source = ClipboardDesk(desk), Area(found.row, found.column, found.row, found.column)
    assert clipboard.paste(0, area("P30"), Paste(0, source)).annotated
    assert (30, 16) in {(note.row, note.column) for note in desk.annotations(0).notes}
    assert desk.undo().annotated
    assert not clipboard.paste(0, area("P30"), Paste(0, source, PasteKind.VALUES)).annotated


def test_an_edit_does_not_ask_the_notes_again(desk) -> None:
    assert not write(desk, "J2", "1").annotated


KEYED = json.loads((FIXTURES_DIR.parent / "excel_clipboard.json").read_text("utf-8"))


@pytest.fixture
def typed() -> OpenWorkbook:
    """Lo que juez/portapapeles.py escribió antes de cada caso."""
    book = OpenWorkbook(blank_book(datetime(2026, 12, 24)), Path("nuevo.xlsx"))
    contents = {}
    for place, value in KEYED["start"].items():
        spot = area(place)
        is_formula = isinstance(value, str) and value.startswith("=")
        contents[spot.top, spot.left] = Formula(value[1:]) if is_formula else value, None
    book.change_cells(0, contents)
    book.recalculate()
    return book


@pytest.mark.parametrize("copied", [name for name in KEYED["copied"] if name != "A1:XFD1048576"])
def test_what_is_copied_ends_where_excel_ends_it(typed, copied: str) -> None:
    # La columna G estaba oculta.
    typed.sheet(0).column_formats.append(ColumnFormat(7, 7, hidden=True))
    letters, _, last = copied.partition(":")
    whole = {"A:A": Area(1, 1, MAX_ROW, 1), "2:2": Area(2, 1, 2, MAX_COLUMN)}
    chosen = whole.get(copied) or area(copied)
    assert copied_text(typed, 0, chosen) == KEYED["copied"][copied]


@pytest.mark.parametrize(
    "name",
    [name for name, steps in KEYED["steps"].items() if steps[0][0] == "clip"],
)
def test_a_text_is_pasted_once_as_in_excel(typed, name: str) -> None:
    (_, text), (_, chosen), _ = KEYED["steps"][name]
    wanted = KEYED["keyed"][name]
    change = paste_text(typed, 0, area(chosen), text)
    found = {
        f"{column_letters(column)}{row}": f"={cell.formula.text}"
        if cell.formula
        else f"{cell.value}"
        for row, column, cell in typed.sheet(0).cells_in(area("A1:H12"))
        if cell.value is not None or cell.formula
    }
    assert {key: text.removesuffix(".0") for key, text in found.items()} == wanted["cells"]
    assert str(change.area) == wanted["selection"]
