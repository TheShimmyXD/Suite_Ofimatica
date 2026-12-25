"""Ordenar una lista, contra lo que dejó Excel (excel_sorting.json)."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from domain.sheets.cells import Cell, CellError, Formula, FormulaKind, RowFormat, Sheet, Table
from domain.sheets.editing import EditError
from domain.sheets.references import Area, column_letters, column_number
from domain.sheets.sorting import SortKey, has_heading, list_around, planned_sort
from domain.sheets.styles import Border, CellStyle, Color, Fill, Font, Side
from paths import FIXTURES_DIR
from services.ooxml.package import read_package
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.workbook_reader import read_shared_strings, read_workbook_info
from tests.fixtures.excel_copying import cell_summary
from tests.fixtures.excel_sorting import BANK, HEADINGS, SORTS

BANKED = json.loads(BANK.read_text("utf-8"))
# Los que solo ordenan, por una columna que no necesita el motor de fórmulas.
PLAIN = [
    case
    for case in SORTS
    if case[0] in "A12J" and case.count(" ordena ") == 1 and ";;" not in case
    and not case.endswith("de lado") and case.split(" ordena ")[1][0] not in "DEH"
]  # fmt: skip


def read_sorting() -> tuple[Sheet, list[CellStyle]]:
    package = read_package((FIXTURES_DIR / "sorting.xlsx").read_bytes())
    info = read_workbook_info(package)
    strings, rich = read_shared_strings(package)
    sheet = read_sheet(package.parts[info.sheets[0].part].data, strings, rich)
    # El libro no trae resultados: el único que hace falta aquí es el de J11.
    sheet.rows[11][10] = replace(sheet.rows[11][10], value="")
    return sheet, list(info.styles)


def read_case(case: str) -> tuple[Area, list[SortKey], bool, bool]:
    place, _, more = case.partition(" ordena ")
    is_bare, exact = more.endswith(" sin encabezado"), more.endswith(" con mayúsculas")
    more = more.removesuffix(" sin encabezado").removesuffix(" con mayúsculas")
    keys = [SortKey(column_number(key[0]), key.endswith(" desc")) for key in more.split(",")]
    area = Area.parse("A1:XFD12" if place == "1:12" else "A1:G1048576" if place == "A:G" else place)
    return area, keys, not is_bare, exact


def summaries(sheet: Sheet, styles: list[CellStyle]) -> dict[str, str]:
    return {
        f"{column_letters(column)}{row}": cell_summary(sheet, row, column, styles)
        for row, cells in sheet.rows.items()
        for column in cells
    }


@pytest.mark.parametrize("case", PLAIN)
def test_sorts_like_excel(case):
    sheet, styles = read_sorting()
    area, keys, heading, exact = read_case(case)
    banked = BANKED["sorts"][case]
    if "error" in banked:
        with pytest.raises(EditError):
            planned_sort(sheet, area, keys, styles, has_heading=heading, exact=exact)
        return
    before = summaries(sheet, styles)
    plan = planned_sort(sheet, area, keys, styles, has_heading=heading, exact=exact)
    for (row, column), cell in plan.cells.items():
        cells = sheet.rows.setdefault(row, {})
        cells.pop(column, None)
        if (row, column) in plan.looks:
            styles.append(plan.looks[row, column])
            cell = replace(cell or Cell(), style=len(styles) - 1)
        if cell is not None:
            cells[column] = cell
    after = summaries(sheet, styles)
    changed = {
        key: after.get(key) for key in {**before, **after} if before.get(key) != after.get(key)
    }
    names = {key.removeprefix("Hoja1 "): text for key, text in banked.items()}
    expected = {key: text for key, text in names.items() if key[-1].isdigit() and key.isalnum()}
    assert changed == {key: text for key, text in expected.items() if " " not in key}
    assert banked["Hoja1 sortState"].partition("ref=")[2].partition(">")[0] == str(plan.area)


def sheet_of(rows: list[list[object]], look: str) -> tuple[Sheet, list[CellStyle]]:
    """Una hoja con esas filas, y el aspecto del caso puesto donde dice."""
    plain = CellStyle()
    line = Side("thin", None)
    looks = {
        "cursiva": replace(plain, font=replace(Font(), italic=True)),
        "relleno": replace(plain, fill=Fill("solid", Color("rgb", "FFFFFF00"))),
        "borde": replace(plain, border=replace(Border(), bottom=line)),
    }
    name, _, where = look.partition(" ")
    styles = [plain, looks.get(name, replace(plain, font=replace(Font(), bold=True)))]
    wide = column_letters(len(rows[0]))
    whole = {"": f"A1:{wide}1", "todo": f"A1:{wide}{len(rows)}"}
    place = whole.get(where, where if where[-1:].isdigit() else f"{where}1")
    area = Area.parse(place) if name else None
    sheet = Sheet()
    for row, values in enumerate(rows, 1):
        for column, value in enumerate(values, 1):
            if value == "=NA()":
                value = CellError("#N/A")
            elif isinstance(value, str) and value.startswith("=DATE"):
                value = 46024.0
            elif isinstance(value, str):
                value = float(value) if value.isdecimal() else value.strip('="')
            styled = area is not None and area.contains(Area(row, column, row, column))
            if value is not None or styled:
                sheet.rows.setdefault(row, {})[column] = Cell(value, style=int(styled))
    return sheet, styles


@pytest.mark.parametrize("case", HEADINGS)
def test_finds_heading_like_excel(case):
    rows, _, look = HEADINGS[case]
    sheet, styles = sheet_of(rows, look)
    area = Area(1, 1, len(rows), len(rows[0]))
    assert has_heading(sheet, area, styles) == BANKED["headings"][case]


@pytest.mark.parametrize(
    ("place", "area", "heading"),
    [("B4", "A1:G9", True), ("A21", "A20:C22", False), ("J4", "J1:J5", True), ("A2:G9", "A2:G9", True), ("A30:B30", "A30:B32", False)],
)  # fmt: skip
def test_finds_list_around_a_cell(place, area, heading):
    sheet, styles = read_sorting()
    assert list_around(sheet, Area.parse(place), styles) == (Area.parse(area), heading)


def test_a_key_outside_the_list_is_refused():
    sheet, styles = read_sorting()
    with pytest.raises(EditError):
        planned_sort(sheet, Area.parse("A1:G9"), [SortKey(8)], styles, has_heading=True)


def test_an_array_of_one_cell_goes_with_its_row():
    sheet = Sheet()
    for row, value in enumerate((3.0, 1.0), 1):
        sheet.rows[row] = {1: Cell(value)}
    one = Area(1, 2, 1, 2)
    sheet.rows[1][2] = Cell(6.0, Formula("SUM(A1:A1*2)", FormulaKind.ARRAY, one))
    plan = planned_sort(sheet, Area(1, 1, 2, 2), [SortKey(1)], [CellStyle()], has_heading=False)
    assert plan.cells[2, 2].formula == Formula("SUM(A2:A2*2)", FormulaKind.ARRAY, Area(2, 2, 2, 2))


def test_merged_cells_of_one_size_are_sorted():
    sheet, styles = read_sorting()
    area, heading = list_around(sheet, Area.parse("A30:B30"), styles)
    plan = planned_sort(sheet, area, [SortKey(1)], styles, has_heading=heading)
    order = [cell.value for (_, column), cell in sorted(plan.cells.items()) if column == 1]
    # Lo mismo que deja el botón de Excel ("A30 botón asc").
    assert order == ["a", "b", "c"]
    assert BANKED["sorts"]["A30 botón asc"]["Hoja1 A30"] == "'a' []"


def numbers(*values: float | str | None) -> Sheet:
    return Sheet({row: {1: Cell(value)} for row, value in enumerate(values, 1)})


def test_a_piece_of_an_array_is_refused():
    sheet = numbers(3, 2, 1)
    sheet.rows[1][2] = Cell(6, Formula("A1:A3*2", FormulaKind.ARRAY, Area(1, 2, 3, 2)))
    with pytest.raises(EditError, match="matriz"):
        planned_sort(sheet, Area(1, 1, 3, 2), [SortKey(1)], [CellStyle()], has_heading=False)


@pytest.mark.parametrize(("area", "fits"), [("A1:A5", False), ("A2:A5", False), ("A2:A4", True)])
def test_heading_and_totals_of_a_table_stay(area, fits):
    sheet = numbers("Dato", 3, 2, 1, 6)
    sheet.tables = [Table(Area(1, 1, 5, 1), 1, 1)]
    order = [SortKey(1)]
    if fits:
        plan = planned_sort(sheet, Area.parse(area), order, [CellStyle()], has_heading=False)
        assert plan.came_from == {2: 4, 4: 2}
        return
    with pytest.raises(EditError, match="tabla"):
        planned_sort(sheet, Area.parse(area), order, [CellStyle()], has_heading=False)


@pytest.mark.parametrize("descends", [False, True])
def test_empty_cells_go_last_both_ways(descends):
    sheet = numbers(None, 2, None, 1)
    plan = planned_sort(
        sheet, Area(1, 1, 4, 1), [SortKey(1, descends)], [CellStyle()], has_heading=False
    )
    ordered = [plan.came_from.get(row, row) for row in range(1, 5)]
    assert ordered == ([2, 4, 1, 3] if descends else [4, 2, 1, 3])


def test_small_letters_go_first_only_when_asked():
    sheet = numbers("AB", "ab")
    area, order = Area(1, 1, 2, 1), [SortKey(1)]
    plain = planned_sort(sheet, area, order, [CellStyle()], has_heading=False)
    exact = planned_sort(sheet, area, order, [CellStyle()], has_heading=False, exact=True)
    assert (plain.came_from, exact.came_from) == ({}, {1: 2, 2: 1})


def test_an_empty_cell_takes_its_row_look_along():
    sheet = numbers(2, 1)
    sheet.row_formats[1] = RowFormat(style=1)
    sheet.rows[2][2] = Cell(5)
    styles = [CellStyle(), CellStyle(font=replace(Font(), bold=True))]
    plan = planned_sort(sheet, Area(1, 1, 2, 2), [SortKey(1)], styles, has_heading=False)
    assert plan.cells[2, 2] == Cell(style=1)


def test_merged_cells_of_two_shapes_are_refused():
    sheet = numbers(3, 2, 1)
    sheet.merged = [Area.parse(text) for text in ("A1:B1", "A2:A3", "B2:B3")]
    with pytest.raises(EditError, match="combinadas"):
        planned_sort(sheet, Area(1, 1, 3, 2), [SortKey(1)], [CellStyle()], has_heading=False)
