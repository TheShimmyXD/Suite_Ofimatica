"""Pegar en un libro abierto: altos de fila, deshacer, guardar y lo que se rechaza."""

from __future__ import annotations

import pytest

from app.pasting import Paste
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Formula
from domain.sheets.editing import EditError
from domain.sheets.pasting import PasteKind
from domain.sheets.references import Area, parse_cell
from paths import FIXTURES_DIR


def opened(name: str = "copying") -> OpenWorkbook:
    book = open_workbook(FIXTURES_DIR / f"{name}.xlsx")
    book.recalculate()
    return book


def paste(book: OpenWorkbook, source: str, target: str, kind: PasteKind = PasteKind.ALL):
    return book.paste_cells(0, Area.parse(target), Paste(0, Area.parse(source), kind))


# Medido en el Excel 2024 de la VM el 2026-12-23: las filas que cambian de alto.
@pytest.mark.parametrize(
    ("source", "target", "kind", "changes"),
    [
        ("G6", "J10", PasteKind.ALL, {10}),
        ("G6", "J10", PasteKind.VALUES, set()),
        ("G6", "J10", PasteKind.FORMULAS, set()),
        ("G6", "J10", PasteKind.FORMATS, set()),
        ("G6", "D11", PasteKind.VALUES, set()),
        ("A2", "J20", PasteKind.ALL, set()),
    ],
)
def test_row_height_follows_what_is_pasted(source, target, kind, changes) -> None:
    assert set(paste(opened(), source, target, kind).before.heights) == changes


def test_format_with_wrap_makes_the_row_grow() -> None:
    book = opened()
    book.change_cells(0, {(10, 10): ("un texto largo que no cabe en la columna", None)})
    change = paste(book, "G6", "J10", PasteKind.FORMATS)
    assert set(change.after.heights) == {10}
    book.put_back(0, change.before)
    assert book.sheet(0).row_formats.get(10) is None


def test_pasted_formula_is_calculated_and_saved(tmp_path) -> None:
    book = opened()
    paste(book, "A2:B3", "J20")
    book.recalculate()
    assert book.sheet(0).cell(21, 11).value == 40
    book.save_as(tmp_path / "pegado.xlsx")
    again = open_workbook(tmp_path / "pegado.xlsx").sheet(0)
    assert again.cell(21, 11).formula == Formula("J21*2")
    assert again.cell(21, 11).style == book.sheet(0).cell(2, 2).style


def test_undone_paste_leaves_nothing_to_save() -> None:
    book = opened()
    change = paste(book, "G2:H3", "A2")
    assert book.has_changes
    book.put_back(0, change.before)
    assert not book.has_changes


def test_header_of_a_table_is_not_covered() -> None:
    book = opened("table")
    with pytest.raises(EditError, match="encabezado"):
        paste(book, "D4", "B3")
    assert not book.has_changes


def test_paste_from_another_sheet_reads_that_sheet() -> None:
    book = opened()
    book.paste_cells(0, Area.parse("J5"), Paste(1, Area.parse("B2:C3")))
    values = [book.sheet(0).cell(*parse_cell(spot)) for spot in ("J5", "J6", "K6")]
    assert [cell.value for cell in values] == [100, 200, 300]


def test_rejected_paste_keeps_the_merged_cells() -> None:
    book = opened("table")
    merged = [Area.parse("L20:M21")]
    book.sheet(0).merged = list(merged)
    with pytest.raises(EditError, match="encabezado"):
        paste(book, "D4", "B3")
    assert book.sheet(0).merged == merged


def test_row_shrinks_when_its_text_is_covered() -> None:
    book = opened()
    paste(book, "G6", "J10")
    change = paste(book, "F10", "J10", PasteKind.VALUES)
    assert set(change.before.heights) == {10}
    assert book.sheet(0).row_formats.get(10) is None


def test_pasted_format_is_saved(tmp_path) -> None:
    book = opened()
    change = paste(book, "B2", "A3", PasteKind.FORMATS)
    assert book.has_changes
    book.save_as(tmp_path / "formato.xlsx")
    cell = open_workbook(tmp_path / "formato.xlsx").sheet(0).cell(3, 1)
    assert (cell.value, cell.style) == (20, book.sheet(0).cell(2, 2).style)
    book.put_back(0, change.before)
    assert book.sheet(0).cell(3, 1).style == 0
