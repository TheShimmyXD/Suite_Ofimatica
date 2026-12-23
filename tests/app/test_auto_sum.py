"""La autosuma, contra lo que hizo Excel con las mismas teclas (suma y subtotales de excel_helps.json)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.desk import WorkbookDesk
from app.desk_views import AutoSummed, Spot
from domain.formulas.areas import areas_in
from domain.formulas.local import to_file
from domain.sheets.entry import formula_text
from domain.sheets.formatting import FormatChange
from domain.sheets.references import Area
from paths import FIXTURES_DIR

BANK = json.loads((Path(__file__).parents[1] / "fixtures" / "excel_helps.json").read_text("utf-8"))
SHEETS = {"Hoja1": 0, "Mi hoja": 1, "Sumas": 2, "Filtro": 3}
# Junto a una tabla, Excel le pone una fila de totales y nombra sus columnas. La suite aún no.
IN_TABLE = {("Hoja1", "I7"), ("Hoja1", "L4")}
# Solo Alt+= y una vez: lo que se teclea antes o después es de la ventana.
CASES = [
    (sheet, area, seen[0], cells)
    for (sheet, area, steps, _), (seen, cells) in BANK["suma"] + BANK["subtotales"]
    if steps == ["%="] and (sheet, area) not in IN_TABLE
]


@pytest.fixture
def desk() -> WorkbookDesk:
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "helping.xlsx")
    desk.recalculate()
    return desk


def shown(text: str) -> str:
    """Lo que Excel escribió, como lo muestra la suite: con los nombres en inglés (D-12)."""
    return formula_text(to_file(text[1:])) if text.startswith("=") else text


def area_of(text: str) -> Area:
    """También columnas y filas enteras: E:E."""
    ((_, area),) = areas_in(text)
    return area


def summed(desk: WorkbookDesk, sheet: str, area: str) -> AutoSummed:
    chosen = area_of(area)
    return desk.auto_sum(SHEETS[sheet], chosen, Spot(chosen.top, chosen.left))


def text_at(desk: WorkbookDesk, sheet: str, cell: str) -> str:
    spot = Area.parse(cell)
    return desk.entry(SHEETS[sheet], spot.top, spot.left).text


@pytest.mark.parametrize(
    ("sheet", "area", "seen", "cells"), CASES, ids=[f"{sheet}!{area}" for sheet, area, *_ in CASES]
)
def test_adds_what_excel_adds(
    desk: WorkbookDesk, sheet: str, area: str, seen: dict, cells: dict
) -> None:
    found = summed(desk, sheet, area)
    assert (found.draft is None) == ("Listo" in seen["mode"])
    if found.draft:
        draft = found.draft
        assert draft.text == shown(seen["text"])
        chosen = seen["text"][seen["from"] : seen["to"]]
        assert draft.text[draft.start : draft.end] == chosen
        assert draft.text[draft.end :] == ")"
        assert found.selection == Area(draft.row, draft.column, draft.row, draft.column)
        return
    assert found.selection == area_of(cells["elegido"].split("!")[1])
    expected = {cell: shown(text) for cell, text in cells.items() if cell != "elegido"}
    assert {cell: text_at(desk, sheet, cell) for cell in expected} == expected


TYPED = [
    (area, steps, seen[-1]["text"], cells)
    for (_, area, steps, _), (seen, cells) in BANK["suma"] + BANK["subtotales"]
    if len(steps) > 1 and steps[-1] == "%=" and all(step.endswith("~") for step in steps[:-1])
]


@pytest.mark.parametrize(("area", "steps", "text", "cells"), TYPED)
def test_adds_after_typing_what_excel_adds(
    desk: WorkbookDesk, area: str, steps: list[str], text: str, cells: dict
) -> None:
    spot = Area.parse(area)
    for down, step in enumerate(steps[:-1]):
        typed = step.removesuffix("~").replace("{(}", "(").replace("{)}", ")")
        desk.edit(SHEETS["Sumas"], spot.top + down, spot.left, typed)
    below = Area(spot.top + len(steps) - 1, spot.left, spot.top + len(steps) - 1, spot.left)
    draft = summed(desk, "Sumas", str(below)).draft
    assert draft is not None
    assert draft.text == shown(text)


@pytest.mark.parametrize("typed", ["=SUM(A50)", "=SUM(A51)"])
@pytest.mark.parametrize("area", ["A50:A52", "A50:A51"])
def test_a_sum_at_the_end_is_written_again(desk: WorkbookDesk, typed: str, area: str) -> None:
    desk.edit(SHEETS["Sumas"], 52, 1, typed)
    assert summed(desk, "Sumas", area).selection == Area.parse("A50:A52")
    assert text_at(desk, "Sumas", "A52") == "=SUM(A50:A51)"


def test_empty_cells_with_format_are_not_added(desk: WorkbookDesk) -> None:
    desk.format(SHEETS["Sumas"], Area.parse("A1:D4"), FormatChange(bold=True))
    summed(desk, "Sumas", "A1:C3")
    assert [text_at(desk, "Sumas", cell) for cell in ("A4", "B4")] == ["=SUM(A1:A3)", ""]


def test_a_corner_adds_the_sums_above_it(desk: WorkbookDesk) -> None:
    summed(desk, "Sumas", "F30:H33")
    draft = summed(desk, "Sumas", "H33").draft
    assert draft is not None
    assert draft.text == "=SUM(H30:H32)"


def test_a_table_already_added_stays_the_same(desk: WorkbookDesk) -> None:
    for _ in range(2):
        assert summed(desk, "Sumas", "F30:H33").selection == Area.parse("F30:H33")
        # Una suma que se quedó corta se rehace, también con la esquina ya escrita.
        assert text_at(desk, "Sumas", "F33") == "=SUM(F30:F32)"
        desk.edit(SHEETS["Sumas"], 33, 6, "=SUM(F31:F32)")
    assert text_at(desk, "Sumas", "H33") == "=SUM(F33:G33)"
    assert text_at(desk, "Sumas", "F34") == ""


def test_titles_of_rows_and_columns_are_left_out(desk: WorkbookDesk) -> None:
    desk.edit(SHEETS["Sumas"], 31, 10, "x")
    found = summed(desk, "Sumas", "J30:L33")
    assert found.selection == Area.parse("K31:L33")
    assert text_at(desk, "Sumas", "L33") == "=SUM(L31:L32)"


def test_written_sums_are_undone_in_one_step(desk: WorkbookDesk) -> None:
    summed(desk, "Sumas", "A30:D33")
    assert text_at(desk, "Sumas", "D33") == "=SUM(A33:C33)"
    assert not desk.undo().state.can_undo
    assert [text_at(desk, "Sumas", cell) for cell in ("A33", "D30", "D33")] == ["", "", ""]


def test_sums_that_were_already_there_do_not_count_as_a_change(desk: WorkbookDesk) -> None:
    edited = summed(desk, "Sumas", "A50:A52").edited
    assert edited is not None
    assert edited.sheet is None
    assert not edited.state.can_undo


def test_arrows_can_change_a_single_range(desk: WorkbookDesk) -> None:
    single, several = summed(desk, "Sumas", "A4").draft, summed(desk, "Sumas", "M7").draft
    assert single is not None
    assert single.pointed == Area.parse("A1:A3")
    assert several is not None
    assert several.pointed is None
