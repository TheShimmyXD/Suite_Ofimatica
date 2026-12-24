"""Qué dejan el controlador de relleno, Ctrl+D y Ctrl+J, contra Excel (excel_copying.json)."""

from __future__ import annotations

import json
import re

import pytest

from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Cell, Formula, RowFormat
from domain.sheets.editing import EditError
from domain.sheets.filling import FillKind
from domain.sheets.history import Change
from domain.sheets.references import Area, parse_cell
from paths import FIXTURES_DIR
from tests.app.test_excel_pasting import RX_CELL, as_saved, summary
from tests.fixtures.excel_copying import BANK, BOOKS
from tests.services.test_excel_copying import place

BANKED = json.loads(BANK.read_text("utf-8"))
KINDS = {
    "": FillKind.NORMAL,
    "copia": FillKind.COPY,
    "serie": FillKind.SERIES,
    "formatos": FillKind.FORMATS,
    "sinformato": FillKind.NO_FORMATS,
}
RX_FILL = re.compile(r"(\S+) rellena (\S+)(?: (\w+))?")
RX_REPEAT = re.compile(r"(\S+) (abajo|derecha)")
# En qué se aparta la suite a sabiendas; cada una está en LIMITES.
DIFFERENT = {
    "A1:A5 filtra >25 ;; B1:B5 derecha": "con filas ocultas en medio, Excel no hace nada",
    "A1:A5 filtra >25 ;; J1 = 5 ;; J1 rellena J1:J5": "con ratón Excel no llena lo oculto; por COM, sí",
    "C8 rellena C8:D8": "los totales de una tabla no se editan",
    "D8 derecha": "los totales de una tabla no se editan",
}
# Excel no hace nada y tampoco avisa; la suite dice por qué.
SILENT = ("G2:H8 abajo", "F1:H4 abajo", "2:4 abajo")


def cases() -> list[tuple[str, str]]:
    return [
        (name, case)
        for name in ("copying", "table")
        for case in BOOKS[name]
        if "{" not in case
        and any(rx.fullmatch(case.split(" ;; ")[-1]) for rx in (RX_FILL, RX_REPEAT))
    ]


def fill(book: OpenWorkbook, names: list[str], step: str) -> tuple[int, Change]:
    """Hace el último paso de un caso y dice en qué hoja."""
    if match := RX_FILL.fullmatch(step):
        (name, source), (_, target) = place(match[1]), place(match[2])
        index = names.index(name)
        return index, book.fill_cells(index, source, target, KINDS[match[3] or ""])
    match = RX_REPEAT.fullmatch(step)
    name, area = place(match[1])
    index = names.index(name)
    return index, book.repeat_first(index, area, is_down=match[2] == "abajo")


@pytest.mark.parametrize(("name", "case"), cases())
def test_filled_cells_are_as_in_excel(
    name: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if case in DIFFERENT:
        pytest.skip(DIFFERENT[case])
    book, banked = open_workbook(FIXTURES_DIR / f"{name}.xlsx"), BANKED[name][case]
    book.recalculate()
    names = [info.name for info in book.info.sheets]
    sheets = {each: book.sheet(i) for i, each in enumerate(names)}
    before = {each: summary(book, sheet, each) for each, sheet in sheets.items()}
    *steps, last = case.split(" ;; ")
    hidden = [int(found[1]) for key in banked if (found := re.fullmatch(r"Hoja1 fila (\d+)", key))]
    for row in hidden:
        sheets["Hoja1"].row_formats[row] = RowFormat(hidden=True)
    monkeypatch.setattr(
        "app.pasting.filtered_areas", lambda *_: [Area.parse("A1:A5")] if hidden else []
    )
    for step in steps:
        if match := re.fullmatch(r"(\S+) = (=?)(.*)", step):
            where, area = place(match[1])
            formula = Formula(match[3]) if match[2] else None
            value = float(match[3]) if match[3].isdigit() else match[3]
            # Al escribir =A2, Excel le pone a la celda el formato de A2.
            style = sheets[where].style_at(*parse_cell("A2")) if match[3] == "A2" else 0
            spot = Cell(None if formula else value, formula, style)
            sheets[where].rows.setdefault(area.top, {})[area.left] = spot
    untouched = {each: summary(book, sheet, each) for each, sheet in sheets.items()}
    if "error" in banked or case in SILENT:
        with pytest.raises(EditError):
            fill(book, names, last)
        assert untouched == {each: summary(book, sheet, each) for each, sheet in sheets.items()}
        return
    index, change = fill(book, names, last)
    changed = names[index]
    wanted = dict(before[changed])
    for key, text in banked.items():
        found = RX_CELL.fullmatch(key)
        if key == f"{changed} combinadas":
            wanted[key] = " ".join(sorted((text or "").split()))
        elif found and found[1] == changed:
            wanted[key] = text and as_saved(text)
    filled = summary(book, sheets[changed], changed)
    assert filled == {key: text for key, text in wanted.items() if text is not None}
    book.put_back(index, change.before)
    assert summary(book, sheets[changed], changed) == untouched[changed]
    book.put_back(index, change.after)
    assert summary(book, sheets[changed], changed) == filled
