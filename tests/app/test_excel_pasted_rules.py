"""Qué reglas, validaciones, enlaces y notas deja pegar y rellenar, contra Excel (excel_copying.json)."""

from __future__ import annotations

import json
import re

import pytest

from app.pasting import Paste
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Cell, RowFormat
from domain.sheets.history import Change
from domain.sheets.references import Area, parse_cell
from paths import FIXTURES_DIR
from tests.app.test_excel_cutting import meaning, merged, spots, summary, untouched
from tests.app.test_excel_filling import KINDS as FILL_KINDS
from tests.app.test_excel_filling import RX_FILL, RX_REPEAT
from tests.app.test_excel_pasting import KINDS, RX_PASTE
from tests.fixtures.excel_copying import BANK, BOOKS
from tests.services.test_excel_copying import place

BANKED = json.loads(BANK.read_text("utf-8"))
RX_WRITE = re.compile(r"([A-Z]+\d+) = (\d+)")
RX_EXTRA = re.compile(r"\S+ (?:(?:regla|validación|enlace) .*|(?:cajas de )?notas)", re.DOTALL)
SILENT = ("G2:H8 abajo", "F1:H4 abajo", "2:4 abajo", "B1:B5 derecha")
# En qué se aparta la suite a sabiendas; está en LIMITES.
DIFFERENT = {"G5 > G2": "Excel no pega nada"}


def steps_of(case: str) -> list[str]:
    return [step for step in case.split(" ;; ") if " filtra " not in step]


def cases() -> list[tuple[str, str]]:
    return [
        (name, case)
        for name in ("copying", "structure", "rules")
        for case in BOOKS[name]
        if "error" not in BANKED[name][case]
        and not any(case.endswith(silent) for silent in SILENT)
        and all(
            any(rx.fullmatch(step) for rx in (RX_PASTE, RX_FILL, RX_REPEAT, RX_WRITE))
            for step in steps_of(case)
        )
    ]


def do(book: OpenWorkbook, step: str) -> tuple[int, Change] | None:
    names = [info.name for info in book.info.sheets]
    if match := RX_WRITE.fullmatch(step):
        row, column = parse_cell(match[1])
        book.sheet(0).rows.setdefault(row, {})[column] = Cell(float(match[2]))
        return None
    if match := RX_PASTE.fullmatch(step):
        (source_name, source), (name, target) = place(match[1]), place(match[2])
        words = (match[3] or "todo").split()
        kind = KINDS.get(words[0], KINDS["todo"])
        paste = Paste(names.index(source_name), source, kind, "trasponer" in words)
        index = names.index(name)
        return index, book.paste_cells(index, target, paste)
    if match := RX_FILL.fullmatch(step):
        (name, source), (_, target) = place(match[1]), place(match[2])
        index = names.index(name)
        return index, book.fill_cells(index, source, target, FILL_KINDS[match[3] or ""])
    match = RX_REPEAT.fullmatch(step)
    name, area = place(match[1])
    index = names.index(name)
    return index, book.repeat_first(index, area, is_down=match[2] == "abajo")


def extras(found: dict[str, str | None]) -> dict[object, object]:
    """
    Solo lo que las celdas llevan encima. Un enlace, celda a celda: Excel escribe a veces dos
    donde la suite deja uno que las abarca.
    """
    result = {}
    kept = {key: text for key, text in found.items() if RX_EXTRA.fullmatch(key)}
    for key, text in meaning(kept).items():
        if not isinstance(key, str) or " enlace " not in key:
            result[key] = text
            continue
        sheet, _, first = key.split(" ")
        last, _, address = text.partition(": ")
        # Un enlace de una celda viene sin su final.
        area = Area.parse(f"{first}:{last}" if address else first)
        result |= {(sheet, "enlace", spot): address or last.strip() for spot in spots(area)}
    return result


@pytest.mark.parametrize(("name", "case"), cases())
def test_what_cells_carry_is_as_in_excel(
    name: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if case in DIFFERENT:
        pytest.skip(DIFFERENT[case])
    book, banked = open_workbook(FIXTURES_DIR / f"{name}.xlsx"), BANKED[name][case]
    hidden = [int(found[1]) for key in banked if (found := re.fullmatch(r"Hoja1 fila (\d+)", key))]
    for row in hidden:
        book.sheet(0).row_formats[row] = RowFormat(hidden=True)
    monkeypatch.setattr(
        "app.pasting.filtered_areas",
        lambda _, index: [Area.parse("A1:B5")] if hidden and index == 0 else [],
    )
    done = [do(book, step) for step in steps_of(case)]
    found = extras(summary(book))
    assert found == extras(merged(untouched(name), banked))
    for index, change in reversed([one for one in done if one]):
        book.put_back(index, change.before)
    if not any(RX_WRITE.fullmatch(step) for step in steps_of(case)):
        assert not book.has_changes
    for index, change in [one for one in done if one]:
        book.put_back(index, change.after)
    assert extras(summary(book)) == found
