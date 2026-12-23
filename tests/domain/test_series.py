"""Los rellenos de una serie, contra lo que dejó Excel (excel_copying.json)."""

from __future__ import annotations

import json

import pytest

from domain.formulas.translate import copy_formula
from domain.sheets.cell_text import parsed_format
from domain.sheets.cells import CellError
from domain.sheets.series import Seed, continue_series, moment_of
from domain.sheets.styles import CellStyle
from tests.fixtures.excel_copying import BANK, FILLS, seed_of

COUNT = 7
WAYS = {"abajo": (1, 0), "arriba": (-1, 0), "derecha": (0, 1), "izquierda": (0, -1)}
KINDS = ("normal", "copia", "serie", "sinformato")
# Lo que se deja distinto de Excel, y por qué.
KNOWN = {
    "1 _ 2 _ 4": "Excel escribe también en las vacías de en medio",
    **dict.fromkeys(
        ("1 a 2 a", "01 a", "(1)", "1."), "al escribirlo, Excel lee una hora o un número"
    ),
    "1:00 0:30": "la medianoche sale 0 o 1 según el último decimal",
    "fecha 2": "fechas anteriores a 1900",
    "fecha 2 fecha 1": "fechas anteriores a 1900",
}
BANKED = json.loads(BANK.read_text("utf-8"))["fills"]


def seed(value: object, code: str) -> tuple[Seed, str | None]:
    """Lo escrito en Excel con .Formula: la celda y, si tiene, su fórmula."""
    style = CellStyle(number_format=code, number_format_is_builtin=False)
    if value == "#N/A":
        value = CellError("#N/A")
    elif isinstance(value, str) and value.startswith("="):
        return Seed(None, True), value[1:]
    elif isinstance(value, str):
        value = value.removeprefix("'")
    sections = parsed_format(style).numbers
    return Seed(
        value, moment=moment_of(sections[0] if sections else None, style.number_format)
    ), None


@pytest.mark.parametrize("case", [case for case in FILLS if case[2] in KINDS], ids=" | ".join)
def test_series_goes_on_as_in_excel(case: tuple[str, str, str]) -> None:
    name, way, kind = case
    if name in KNOWN:
        pytest.skip(KNOWN[name])
    code, texts = seed_of(name)
    cells = [seed(text, code) for text in texts]
    down, right = WAYS[way]
    backwards = down + right < 0
    found = continue_series(
        [item for item, _ in cells],
        COUNT,
        backwards=backwards,
        copies=kind == "copia",
        lone_number_grows=kind == "serie",
    )
    shown = []
    for step, item in enumerate(found):
        place = -1 - step if backwards else len(cells) + step
        text, away = cells[item.source][1], place - item.source
        value = (
            f"={copy_formula(text, away * abs(down), away * abs(right))}" if text else item.value
        )
        shown.append(value.code if isinstance(value, CellError) else value)
    wanted = [value for value, _ in BANKED[" | ".join(case)]]
    assert [_plain(value) for value in shown] == [_plain(value) for value in wanted]


def _plain(value: object) -> object:
    """Los números, sin el ruido de las últimas cifras."""
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    return round(float(value), 9) + 0.0 if is_number else value
