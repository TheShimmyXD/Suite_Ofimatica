"""Rellenar en un libro abierto: altos de fila, cálculo, tablas y lo que se rechaza."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.workbooks import OpenWorkbook, open_workbook
from domain.formulas.moving import next_columns
from domain.sheets.cells import Formula, RowFormat
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from paths import FIXTURES_DIR


def opened(name: str = "copying") -> OpenWorkbook:
    book = open_workbook(FIXTURES_DIR / f"{name}.xlsx")
    book.recalculate()
    return book


def fill(book: OpenWorkbook, source: str, target: str):
    return book.fill_cells(0, Area.parse(source), Area.parse(target))


def test_filled_formulas_are_calculated_and_saved(tmp_path) -> None:
    book = opened()
    fill(book, "A2:B3", "A2:B9")
    book.recalculate()
    assert [book.sheet(0).cell(row, 2).value for row in (8, 9)] == [140, 160]
    book.save_as(tmp_path / "rellenado.xlsx")
    again = open_workbook(tmp_path / "rellenado.xlsx").sheet(0)
    assert again.cell(9, 2).formula == Formula("A9*2")
    assert again.cell(8, 1).value == 70


def test_wrapped_text_makes_the_filled_rows_grow_and_undo_restores_them() -> None:
    book = opened()
    change = fill(book, "G6", "G6:G8")
    assert set(change.after.heights) == {7, 8}
    assert change.area == Area.parse("G6:G8")
    book.put_back(0, change.before)
    assert not {7, 8} & {*book.sheet(0).row_formats}


@pytest.mark.parametrize("target", ["A2:B3", "A3:B9", "A1:B9", "A2:C9", "A2:B2"])
def test_only_one_way_out_of_what_is_chosen(target: str) -> None:
    book = opened()
    with pytest.raises(EditError, match="un solo lado"):
        fill(book, "A2:B3", target)


def test_array_formula_is_not_filled_and_nothing_changes() -> None:
    book = opened()
    cell = book.sheet(0).cell(2, 2)
    array = Formula("A2:A5*2", kind=type(cell.formula.kind).ARRAY, area=Area.parse("J2:J5"))
    book.sheet(0).rows[2][10] = replace(cell, formula=array)
    before = {row: dict(cells) for row, cells in book.sheet(0).rows.items()}
    with pytest.raises(EditError, match="matricial"):
        fill(book, "J2:J5", "J2:K5")
    assert before == {row: dict(cells) for row, cells in book.sheet(0).rows.items()}


def test_text_with_runs_loses_them_when_its_number_grows() -> None:
    book = opened()
    cells = book.sheet(0).rows[10]
    cells[4] = replace(cells[4], value="Item 1")
    fill(book, "D10", "D10:D11")
    grown = book.sheet(0).cell(11, 4)
    assert (grown.value, grown.runs) == ("Item 2", ())


def test_hidden_rows_of_a_filter_are_not_filled(monkeypatch: pytest.MonkeyPatch) -> None:
    book = opened()
    monkeypatch.setattr("app.pasting.filtered_areas", lambda *_: [Area.parse("A1:A5")])
    book.sheet(0).row_formats[3] = RowFormat(hidden=True)
    for area in ("B2:B5", "B2:C5"):
        change = book.repeat_first(0, Area.parse(area), is_down=False)
        assert {row for row, _ in change.after.cells} == {2, 4, 5}


def test_a_merged_area_alone_has_nothing_to_repeat() -> None:
    book = opened()
    assert book.repeat_first(0, Area.parse("G2:H3"), is_down=True).is_empty
    assert book.repeat_first(0, Area.parse("G2:H3"), is_down=False).is_empty


def test_everything_hidden_by_the_filter_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    book = opened()
    monkeypatch.setattr("app.pasting.filtered_areas", lambda *_: [Area.parse("A1:A5")])
    for row in (2, 3):
        book.sheet(0).row_formats[row] = RowFormat(hidden=True)
    with pytest.raises(EditError, match="oculto"):
        book.repeat_first(0, Area.parse("A2:A3"), is_down=True)


@pytest.mark.parametrize(
    ("text", "step", "wanted"),
    [
        ("SUM(T[uno])", 1, "SUM(T['[dos''']])"),
        ("SUM(t['[dos''']])", 1, "SUM(t[tres])"),
        ("SUM(T[tres])", 1, "SUM(T[uno])"),
        ("SUM(T[uno])", -1, "SUM(T[tres])"),
        ("T[[#This Row],[uno]]*2", 2, "T[[#This Row],[tres]]*2"),
        ("SUM(T[[uno]:[tres]])", 1, "SUM(T[[uno]:[tres]])"),
        ('COUNTA(T[#All])&"T[uno]"', 1, 'COUNTA(T[#All])&"T[uno]"'),
        ("SUM(Otra[uno])+T", 1, "SUM(Otra[uno])+T"),
    ],
)
def test_columns_of_a_table_go_on(text: str, step: int, wanted: str) -> None:
    assert next_columns(text, step, {"T": ("uno", "[dos']", "tres")}) == wanted
