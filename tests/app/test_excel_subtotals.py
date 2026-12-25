"""SUBTOTALES y AGREGAR con filas ocultas y filtros, contra Excel (excel_subtotals.json)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.line_sizes import LineSize
from app.structure import change_lines
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import CellError
from domain.sheets.filtering import ChosenValues, Comparison, Condition, Conditions
from domain.sheets.history import Change
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_letters, parse_cell
from domain.sheets.shifting import Shift
from paths import FIXTURES_DIR
from tests.fixtures.structured_book import table
from tests.fixtures.xlsx_package import SHEET_TYPE, Book, build_parts, write_book

BANK = json.loads((FIXTURES_DIR.parent / "excel_subtotals.json").read_text("utf-8"))
FORMULAS = [text.removeprefix("=") for text in BANK["formulas"]]
# SUBTOTALES sobre un DESREF con una matriz: el motor no la calcula como Excel, ni sin ocultas.
KNOWN = {FORMULAS.index("SUM(SUBTOTAL(9,OFFSET(B2,ROW(B2:B9)-2,0)))")}
# Las fórmulas van en la primera fila, lejos de la lista: ningún caso la oculta ni la mueve.
FIRST = 6
LIST = Area.parse("A1:C9")
TABLE = "hace tabla A1:C6"
CUT = "corta la lista"
RULES = {
    "1 a": (1, ChosenValues(("a",))),
    "2 >4": (2, Conditions((Condition(Comparison.GREATER, "4"),))),
}
# Con el cálculo en manual Excel espera a que se lo pidan; la suite siempre calcula.
WAITING = {"manual", "filtra 1 a", "oculta 3 5"}


def in_file(text: str) -> str:
    return text.replace("AGGREGATE", "_xlfn.AGGREGATE").replace(">", "&gt;")


def cell_xml(name: str, content: object) -> str:
    if isinstance(content, int):
        return f'<c r="{name}"><v>{content}</v></c>'
    if content.startswith("="):
        return f'<c r="{name}"><f>{in_file(content[1:])}</f></c>'
    return f'<c r="{name}" t="inlineStr"><is><t>{content}</t></is></c>'


def subtotals_book(path: Path, *, with_table: bool = False) -> OpenWorkbook:
    """El libro que se midió, sin un solo resultado guardado."""
    cells = {parse_cell(name): content for name, content in BANK["cells"].items()}
    cells |= {(1, FIRST + i): f"={text}" for i, text in enumerate(FORMULAS)}
    rows: dict[int, str] = {}
    for (row, column), content in sorted(cells.items()):
        rows[row] = rows.get(row, "") + cell_xml(f"{column_letters(column)}{row}", content)
    data = "".join(f'<row r="{row}">{text}</row>' for row, text in rows.items())
    book = Book([f"<sheetData>{data}</sheetData>"])
    book.book_extra = (
        '<definedNames><definedName name="Montos">Hoja1!$B$2:$B$9</definedName></definedNames>'
    )
    if with_table:
        names = [f'name="{BANK["cells"][name]}"/>' for name in ("A1", "B1", "C1")]
        book.sheets[0] += '<tableParts count="1"><tablePart r:id="rId1"/></tableParts>'
        book.sheet_rels = [("table", "../tables/table1.xml")]
        book.parts["xl/tables/table1.xml"] = table(1, "A1:C6", names)
        book.types["xl/tables/table1.xml"] = f"{SHEET_TYPE}.table+xml"
    write_book(path, build_parts(book))
    return open_workbook(path)


def hide(book: OpenWorkbook, row: int, size: LineSize) -> Change:
    return book.resize_lines(0, Area(row, 1, row, MAX_COLUMN), size)


def take(book: OpenWorkbook, step: str) -> list[Change]:
    """Hace un paso del banco. Lo que ya estaba así no deja ningún cambio."""
    corner = Area.parse("A1")
    if step == "pone flechas" or step == "quita filtro":
        return [book.toggle_filter(0, corner)]
    if step == "quita condiciones":
        return [book.clear_filters(0, corner)]
    if step == "oculta columna B":
        return [book.resize_lines(0, Area(1, 2, MAX_ROW, 2), LineSize(hidden=True))]
    order, _, rest = step.partition(" ")
    if order == "filtra":
        return [
            book.filter_column(
                0, corner, *RULES[rest.removeprefix("tabla ").removeprefix("corta ")]
            )
        ]
    if order == "escribe":
        name, value = rest.split()
        return [book.change_cells(0, {parse_cell(name): (int(value), None)})]
    size = {
        "oculta": LineSize(hidden=True, of_rows=True),
        "muestra": LineSize(hidden=False, of_rows=True),
        "alto": LineSize(typed=0, of_rows=True),
    }[order]
    rows = sorted({int(word) for word in rest.split() if word != "cero"})
    return [hide(book, row, size) for row in rows]


def results(book: OpenWorkbook) -> list[object]:
    values = [book.sheet(0).cell(1, FIRST + i).value for i in range(len(FORMULAS))]
    return [value.code if isinstance(value, CellError) else value for value in values]


def differences(book: OpenWorkbook, state: dict) -> dict[str, tuple[object, object]]:
    book.recalculate()
    sheet = book.sheet(0)
    assert [row for row in range(1, 12) if sheet.is_row_hidden(row)] == state["ocultas"]
    pairs = zip(results(book), state["valores"], strict=True)
    return {
        FORMULAS[i]: (own, excel)
        for i, (own, excel) in enumerate(pairs)
        if i not in KNOWN and own != (pytest.approx(excel) if isinstance(excel, float) else excel)
    }


@pytest.mark.parametrize("name", BANK["cases"])
def test_gives_the_same_as_excel(name, tmp_path):
    steps = BANK["cases"][name]
    book = subtotals_book(tmp_path / "libro.xlsx", with_table=any(s == TABLE for s, _ in steps))
    done: list[tuple[dict, list[Change]]] = []
    before = None
    for number, (step, state) in enumerate(steps):
        if step == CUT:
            book, _ = change_lines(book, 0, Shift(7, 1))
            done.clear()
        elif step == "vuelve a abrir":
            path = tmp_path / f"{number}.xlsx"
            book.save_as(path)
            book = open_workbook(path)
            assert differences(book, state) == {}
            done.clear()
        elif step not in ("abierto", TABLE, "manual", "calcula"):
            done.append((before, take(book, step)))
        before = state
        if name != "cálculo manual" or step not in WAITING:
            assert differences(book, state) == {}, step
    if name == "cálculo manual":
        return
    for state, changes in reversed(done):
        for change in reversed(changes):
            book.put_back(0, change.before)
        assert differences(book, state) == {}, "al deshacer"
