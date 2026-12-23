"""Qué celdas, estilos y combinadas deja un pegado, contra Excel (excel_copying.json)."""

from __future__ import annotations

import json
import re

import pytest

from app.pasting import Paste
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Cell, RowFormat, Sheet
from domain.sheets.editing import EditError
from domain.sheets.history import Change
from domain.sheets.pasting import PasteKind
from domain.sheets.references import column_letters, parse_cell
from paths import FIXTURES_DIR
from tests.fixtures.excel_copying import BANK, BOOKS, cell_summary
from tests.services.test_excel_copying import place, plain

BANKED = json.loads(BANK.read_text("utf-8"))
KINDS = {
    "todo": PasteKind.ALL,
    "valores": PasteKind.VALUES,
    "formulas": PasteKind.FORMULAS,
    "formatos": PasteKind.FORMATS,
}
RX_PASTE = re.compile(r"(\S+) > (\S+?)(?: > (.+))?")
RX_CELL = re.compile(r"(Hoja\d) ([A-Z]+\d+)")
# En qué se aparta la suite a sabiendas; cada una está en LIMITES.
DIFFERENT = {
    "G5 > G2": "Excel no pega nada; la suite deja el #REF!",
    "G2:H3 > H3": "pegar una combinada sobre sí misma no la separa",
    "A2 > G2 > formulas": "Excel repite el valor en las celdas tapadas de la combinada",
}


def cases() -> list[tuple[str, str]]:
    return [
        (name, case)
        for name in ("copying", "structure")
        for case in BOOKS[name]
        if RX_PASTE.fullmatch(case.split(" ;; ")[-1]) and "{" not in case
    ]


def as_saved(text: str) -> str:
    """El fixture no pide conservar el espacio de sus tramos, y Excel lo quita al abrirlo."""
    return plain(text).replace("uno dos", "unodos")


def summary(book: OpenWorkbook, sheet: Sheet, name: str) -> dict[str, str]:
    """Como en el banco: cada celda guardada y las combinadas."""
    found = {
        f"{name} {column_letters(column)}{row}": as_saved(
            cell_summary(sheet, row, column, book.info.styles)
        )
        for row, cells in sheet.rows.items()
        for column in cells
    }
    return found | {f"{name} combinadas": " ".join(sorted(map(str, sheet.merged)))}


@pytest.mark.parametrize(("name", "case"), cases())
def test_pasted_cells_are_as_in_excel(
    name: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if case in DIFFERENT:
        pytest.skip(DIFFERENT[case])
    book, banked = open_workbook(FIXTURES_DIR / f"{name}.xlsx"), BANKED[name][case]
    book.recalculate()
    sheets = {info.name: book.sheet(i) for i, info in enumerate(book.info.sheets)}
    # El banco dice en qué cambia cada caso respecto al libro sin tocar.
    before = {name: summary(book, sheet, name) for name, sheet in sheets.items()}
    *steps, last = case.split(" ;; ")
    hidden = [int(found[1]) for key in banked if (found := re.fullmatch(r"Hoja1 fila (\d+)", key))]
    for row in hidden:
        sheets["Hoja1"].row_formats[row] = RowFormat(hidden=True)
    for step in steps:
        if match := RX_PASTE.fullmatch(step):
            (from_name, source), (to_name, target) = place(match[1]), place(match[2])
            indexes = [*sheets].index(from_name), [*sheets].index(to_name)
            book.paste_cells(indexes[1], target, Paste(indexes[0], source))
        elif match := re.fullmatch(r"([A-Z]+\d+) = (=?)(.*)", step):
            if match[2]:
                pytest.skip(f"la fórmula {match[3]} se mide en test_excel_copying")
            row, column = parse_cell(match[1])
            sheets["Hoja1"].rows.setdefault(row, {})[column] = Cell(float(match[3]))
    source_text, target_text, more = RX_PASTE.fullmatch(last).groups()
    (from_name, source), (to_name, target) = place(source_text), place(target_text)
    words = (more or "todo").split()
    kind = KINDS.get(words[0], PasteKind.ALL)
    index = [*sheets].index(to_name)
    sheet = sheets[to_name]
    asked = Paste([*sheets].index(from_name), source, kind, "trasponer" in words)
    monkeypatch.setattr(
        "app.pasting.filtered_areas", lambda _, i: [source] if hidden and i == 0 else []
    )

    def paste() -> Change:
        plan = book.paste_cells(index, target, asked)
        whole = {f"A{plan.area.top}:XFD{plan.area.bottom}", str(plan.area)}
        letters = column_letters(plan.area.left), column_letters(plan.area.right)
        lines = {f"{plan.area.top}:{plan.area.bottom}", ":".join(letters)}
        assert banked["elegido"].partition("!")[2] in whole | lines
        return plan

    untouched = summary(book, sheet, to_name)
    if "error" in banked:
        with pytest.raises(EditError):
            paste()
        assert summary(book, sheet, to_name) == untouched
        return
    change = paste()
    wanted = dict(before[to_name])
    for key, text in banked.items():
        found = RX_CELL.fullmatch(key)
        if key == f"{to_name} combinadas":
            wanted[key] = " ".join(sorted((text or "").split()))
        elif found and found[1] == to_name:
            wanted[key] = text and as_saved(text)
    wanted = {key: text for key, text in wanted.items() if text is not None}
    book.recalculate()
    pasted = summary(book, sheet, to_name)
    assert pasted == wanted
    book.put_back(index, change.before)
    book.recalculate()
    assert summary(book, sheet, to_name) == untouched
    book.put_back(index, change.after)
    book.recalculate()
    assert summary(book, sheet, to_name) == pasted
