"""El formato condicional de un libro abierto, contra lo que mostró Excel."""

from __future__ import annotations

import json
import shutil

import pytest

from app.desk import WorkbookDesk
from domain.sheets.references import Area, column_letters
from paths import FIXTURES_DIR
from tests.fixtures.ruled_book import BARS, EDITS, LOOKS, SHEETS, look_cell

BANK = json.loads((FIXTURES_DIR.parent / "excel_rules.json").read_text(encoding="utf-8"))
# El relleno que ponen todas las reglas de esas tres hojas.
PINK = "#ffc7ce"
WHOLE = Area(1, 1, 20, 45)
# INDIRECT dentro de una regla no se muestra (LIMITES).
MISSING = {"W4", "W7"}
# FORMULATEXT va aquí sin el prefijo que le pone Excel, que por eso no la reconoce.
EXTRA = {f"AN{row}" for row in range(1, 9)}


@pytest.fixture
def desk(tmp_path):
    shutil.copy(FIXTURES_DIR / "rules.xlsx", tmp_path / "rules.xlsx")
    found = WorkbookDesk()
    found.open(tmp_path / "rules.xlsx")
    return found


def painted(desk: WorkbookDesk, sheet: str) -> set[str]:
    return {
        f"{column_letters(cell.column)}{cell.row}"
        for cell in desk.cells(SHEETS.index(sheet), WHOLE)
        if cell.look is not None and cell.look.fill == PINK
    }


def expected(sheet: str, step: int) -> set[str]:
    found = set(BANK[sheet][step])
    return (found - MISSING) | EXTRA if sheet == "Formulas" else found


@pytest.mark.parametrize("sheet", ["Comparar", "Formulas", "Repetidos"])
def test_same_cells_as_excel(desk, sheet):
    desk.recalculate()
    assert painted(desk, sheet) == expected(sheet, 0)


@pytest.mark.parametrize("sheet", ["Comparar", "Formulas", "Repetidos"])
def test_same_cells_as_excel_after_each_edit(desk, sheet):
    desk.recalculate()
    painted(desk, sheet)
    for step, changes in enumerate(EDITS[sheet], 1):
        for where, ref, text in changes:
            spot = Area.parse(ref)
            edited = desk.edit(SHEETS.index(where), spot.top, spot.left, text)
            # La hoja a la vista se vuelve a pedir aunque el cambio sea en otra.
            assert SHEETS.index(sheet) in edited.sheets
        assert painted(desk, sheet) == expected(sheet, step)
    for _ in range(sum(map(len, EDITS[sheet]))):
        desk.undo()
    assert painted(desk, sheet) == expected(sheet, 0)


def test_rules_wait_for_the_calculation(desk):
    assert not painted(desk, "Comparar")
    # Aspecto no tiene fórmulas: se vuelve a pedir solo por sus reglas.
    assert {SHEETS.index("Comparar"), SHEETS.index("Aspecto")} <= set(desk.recalculate())
    assert painted(desk, "Comparar")


def test_an_edit_is_not_lost_after_looking_at_the_rules(desk):
    """Calcular una regla no se come el aviso de las fórmulas que dependen de una edición."""
    desk.recalculate()
    sheet = SHEETS.index("Formulas")
    desk.edit(sheet, 30, 1, "=$A$1*10")
    for value in ("7", "8"):
        painted(desk, "Formulas")
        desk.edit(sheet, 1, 1, value)
        (cell,) = desk.cells(sheet, Area(30, 1, 30, 1))
        assert cell.text == f"{value}0"


def test_bars_reach_the_window(desk):
    desk.recalculate()
    cells = {(c.row, c.column): c for c in desk.cells(SHEETS.index("Barras"), WHOLE)}
    bar = cells[4, 1].bar
    assert (bar.origin, bar.share, bar.color, bar.gradient) == (0.0, 1.0, "#638ec6", False)
    below = cells[1, 2].bar
    assert (below.backwards, below.color, below.axis) == (True, "#ff0000", "#000000")
    hidden = next(i for i, item in enumerate(BARS, 1) if "showValue" in item.extra)
    assert cells[1, hidden].text == ""
    assert cells[6, 1].bar is None


def test_a_rule_can_stop_the_next_ones(desk):
    desk.recalculate()
    number = next(i for i, look in enumerate(LOOKS) if look.rules[0][1])
    row, column = look_cell(number)
    (cell,) = desk.cells(SHEETS.index("Aspecto"), Area(row, column, row, column))
    assert (cell.look.color, cell.look.fill) == ("#ff0000", None)


def test_number_format_of_a_rule(desk):
    desk.recalculate()
    texts = {cell.text for cell in desk.cells(SHEETS.index("Aspecto"), WHOLE)}
    assert {"1,25 m", "1,3"} <= texts


def test_note_about_rules_not_shown(desk):
    assert "fórmulas" in desk.layout(SHEETS.index("Formulas")).rules_note
    assert desk.layout(SHEETS.index("Comparar")).rules_note is None
