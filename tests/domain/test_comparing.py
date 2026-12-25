"""Comparar dos versiones: salen todos los cambios conocidos y ninguno de más."""

from __future__ import annotations

from dataclasses import replace

import pytest

from domain.comparing.aligning import align, increasing
from domain.comparing.comparing import compare_versions
from domain.comparing.differences import ChangeKind, StylePart
from domain.comparing.line_map import LineMap, Run
from domain.comparing.version import Version
from domain.formulas.moving import shift_formula
from domain.sheets.cells import (
    Cell,
    CellError,
    ColumnFormat,
    Formula,
    FormulaKind,
    RowFormat,
    Sheet,
    Table,
    TextRun,
)
from domain.sheets.references import Area, parse_cell
from domain.sheets.shifting import Shift
from domain.sheets.styles import CellStyle, Color, ColorKind, Fill, Font
from domain.sheets.workbook import SheetInfo, Visibility

YELLOW = CellStyle(fill=Fill("solid", Color(ColorKind.RGB, "FFFFFF00")))
BOLD = CellStyle(font=Font(bold=True))
STYLES = (CellStyle(), YELLOW, BOLD)


def sheet_of(cells: dict[str, object], **details: object) -> Sheet:
    """Las celdas por su nombre: un valor, una fórmula ('=A1', con su resultado) o una Cell."""
    sheet = Sheet(**details)
    for place, content in cells.items():
        row, column = parse_cell(place)
        sheet.rows.setdefault(row, {})[column] = cell_of(content)
    return sheet


def cell_of(content: object) -> Cell:
    if isinstance(content, Cell):
        return content
    if isinstance(content, tuple):
        return replace(cell_of(content[0]), value=content[1])
    if isinstance(content, str) and content.startswith("="):
        return Cell(None, Formula(content[1:]))
    if isinstance(content, int) and not isinstance(content, bool):
        return Cell(float(content))
    return Cell(content)


def version(*sheets: tuple[str, Sheet] | Sheet, styles=STYLES, hidden: tuple = ()) -> Version:
    named = [
        item if isinstance(item, tuple) else (f"Hoja{place}", item)
        for place, item in enumerate(sheets, 1)
    ]
    infos = [
        SheetInfo(name, "", Visibility.HIDDEN if name in hidden else Visibility.VISIBLE)
        for name, _ in named
    ]
    return Version(infos, [sheet for _, sheet in named], styles)


def changes_of(old: Version, new: Version, place: int = 0) -> list[str]:
    """Los de una hoja, como 'value B2>B3': en la vieja y en la nueva."""
    return [
        " ".join(
            [change.kind.value, f"{change.old or ''}>{change.new or ''}"]
            + [part.value for part in change.parts]
        )
        for change in compare_versions(old, new).pairs[place].differences
    ]


def compared(old: dict[str, object], new: dict[str, object]) -> list[str]:
    return changes_of(version(sheet_of(old)), version(sheet_of(new)))


def shifted(cells: dict[str, object], *shifts: Shift) -> dict[str, object]:
    """Lo mismo tras insertar o borrar líneas, con las fórmulas corridas como en Excel."""
    for shift in shifts:
        moved = {}
        for place, content in cells.items():
            spot = shift.place(*parse_cell(place))
            if spot is None:
                continue
            text, *rest = content if isinstance(content, tuple) else (content,)
            if isinstance(text, str) and text.startswith("="):
                text = "=" + shift_formula(text[1:], shift, "Hoja1", "Hoja1")
            moved[str(Area(*spot, *spot))] = (text, *rest) if rest else text
        cells = moved
    return cells


# Una lista como las de siempre: títulos, datos que se repiten, una fórmula por fila y su total.
LEDGER: dict[str, object] = {
    **{f"{letter}1": title for letter, title in zip("ABCD", ("Clave", "Área", "Kg", "Costo"), strict=True)},
    **{f"A{row}": f"C-{row}" for row in range(2, 32)},
    **{f"B{row}": "Taller" if row % 2 else "Campo" for row in range(2, 32)},
    **{f"C{row}": row % 5 for row in range(2, 32)},
    **{f"D{row}": (f"=C{row}*$F$1", 3.0) for row in range(2, 32)},
    "F1": 12.5,
    "C32": ("=SUM(C2:C31)", 60.0),
    "D32": ("=SUM(D2:D31)", 90.0),
}  # fmt: skip


def rows(first: int, last: int) -> str:
    return f"A{first}:XFD{last}"


def columns(first: str, last: str) -> str:
    return f"{first}1:{last}1048576"


def test_two_equal_versions_have_no_changes():
    found = compare_versions(version(sheet_of(LEDGER)), version(sheet_of(LEDGER)))
    assert found.count == 0
    assert found.pairs[0].rows.is_identity


def test_each_kind_of_change_in_a_cell():
    new = {**LEDGER, "C5": 99, "B8": "Bodega", "D10": ("=C10*2", 3.0), "D12": ("=C12*$F$1", 4.0)}
    del new["A20"]
    assert compared(LEDGER, new) == [
        "value C5>C5",
        "value B8>B8",
        "formula D10>D10",
        "result D12>D12",
        "value A20>A20",
    ]


@pytest.mark.parametrize(
    ("old", "new", "kind"),
    [
        (1, "1", "value"),
        (1, True, "value"),
        (0, None, "value"),
        ("", None, "value"),
        (CellError("#N/A"), "#N/A", "value"),
        (5, ("=2+3", 5.0), "formula"),
        (("=2+3", 5.0), 5, "formula"),
        (("=1/0", 0.0), ("=1/0", CellError("#DIV/0!")), "result"),
    ],
)
def test_what_looks_the_same_but_is_not(old, new, kind):
    assert compared({"A1": "x", "B1": old}, {"A1": "x", "B1": new}) == [f"{kind} B1>B1"]


def test_the_sixteenth_digit_and_an_uncalculated_formula_are_not_changes():
    old = {"A1": 0.1 + 0.2, "B1": ("=A1", 0.3), "C1": "=A1"}
    new = {"A1": 0.3, "B1": ("=A1", 0.1 + 0.2), "C1": ("=A1", 0.3)}
    assert compared(old, new) == []


@pytest.mark.parametrize(
    ("shift", "change"),
    [
        (Shift(10, 1), f"lines >{rows(10, 10)}"),
        (Shift(2, 3), f"lines >{rows(2, 4)}"),
        (Shift(31, 1), f"lines >{rows(31, 31)}"),
        (Shift(32, 2), f"lines >{rows(32, 33)}"),
        (Shift(1, 1), f"lines >{rows(1, 1)}"),
        (Shift(10, 1, deletes=True), f"lines {rows(10, 10)}>"),
        (Shift(2, 4, deletes=True), f"lines {rows(2, 5)}>"),
        (Shift(2, 1, by_columns=True), f"lines >{columns('B', 'B')}"),
        (Shift(4, 2, by_columns=True), f"lines >{columns('D', 'E')}"),
        (Shift(1, 1, deletes=True, by_columns=True), f"lines {columns('A', 'A')}>"),
        (Shift(2, 1, deletes=True, by_columns=True), f"lines {columns('B', 'B')}>"),
    ],
)
def test_lines_that_come_in_or_out_are_one_change(shift, change):
    """Las fórmulas que se corrieron con ellas no cambiaron."""
    assert compared(LEDGER, shifted(LEDGER, shift)) == [change]


def test_lines_and_cells_changed_at_once():
    new = shifted(LEDGER, Shift(12, 2), Shift(3, 1, by_columns=True), Shift(25, 1, deletes=True))
    new |= {"A12": "Nueva", "D13": 7, "B14": "Bodega", "C5": "nota", "F1": 1}
    assert compared(LEDGER, new) == [
        f"lines >{columns('C', 'C')}",
        "value >F1".replace(">", "E1>"),
        f"lines >{rows(12, 13)}",
        "value B12>B14",
        f"lines {rows(23, 23)}>",
    ]


def test_an_inserted_line_with_changes_next_to_it():
    new = shifted(LEDGER, Shift(10, 1)) | {"A10": "C-9b", "B9": "Bodega", "C11": 44}
    assert compared(LEDGER, new) == ["value B9>B9", f"lines >{rows(10, 10)}", "value C10>C11"]


def test_what_is_written_after_the_end_is_not_an_inserted_line():
    old = {"A1": 1, "A2": 2, "A3": 3}
    assert compared(old, {**old, "A4": 4, "A5": 5}) == ["value A4>A4", "value A5>A5"]
    assert compared(old, {**old, "A3": 30, "A4": 4}) == ["value A3>A3", "value A4>A4"]
    assert compared(old, {"A1": 1}) == ["value A2>A2", "value A3>A3"]
    assert compared(old, {**old, "B2": "nota"}) == ["value B2>B2"]


def test_a_line_added_after_a_rewritten_one():
    """Se parece un poco a la que se reescribió, pero nadie se corrió."""
    old = {f"{letter}{row}": f"{letter}{row}" for letter in "ABCDE" for row in range(1, 5)}
    new = old | {f"{letter}4": f"otra {letter}" for letter in "ABCDE"}
    new |= {f"{letter}5": f"más {letter}" for letter in "BCDE"} | {"A5": "A4"}
    places = [f"{letter}{row}" for row in (4, 5) for letter in "ABCDE"]
    assert compared(old, new) == [f"value {place}>{place}" for place in places]


def test_a_column_with_the_same_values_in_another_order():
    old = {f"A{row}": f"C-{row}" for row in range(1, 9)} | {f"B{row}": row for row in range(1, 9)}
    new = shifted(old, Shift(2, 1, by_columns=True)) | {f"B{row}": 9 - row for row in range(1, 9)}
    assert compared(old, new) == [f"lines >{columns('B', 'B')}"]


def test_what_new_columns_hold_does_not_hide_a_new_line():
    old = {f"A{row}": f"C-{row}" for row in range(1, 6)}
    new = shifted(old, Shift(1, 3, by_columns=True), Shift(4, 1))
    new |= {f"{letter}{row}": f"{letter}{row}" for letter in "ABC" for row in range(1, 7)}
    assert compared(old, new) == [f"lines >{columns('A', 'C')}", f"lines >{rows(4, 4)}"]


def test_a_replaced_line_is_compared_cell_by_cell():
    new = {**LEDGER, "A10": "Otra", "B10": "Patio", "C10": 71}
    assert compared(LEDGER, new) == ["value A10>A10", "value B10>B10", "value C10>C10"]


def test_an_empty_sheet_that_gets_filled():
    assert compared({}, {"B3": 1}) == ["value B3>B3"]
    assert compared({"B3": 1}, {}) == ["value B3>B3"]


def test_formulas_tell_which_of_several_equal_lines_is_new():
    old = {"A1": "Lista", "A6": "Fin", "C6": ("=A3", 0.0), "D6": ("=SUM(A2:A5)+A4", 0.0)}
    for first in (2, 3, 4, 5):
        new = shifted(old, Shift(first, 1))
        assert compared(old, new) == [f"lines >{rows(first, first)}"]
    del old["D6"]
    new = shifted(old, Shift(2, 1, deletes=True))
    assert compared(old, new) == [f"lines {rows(2, 2)}>"]


def test_format_tells_which_of_several_equal_lines_is_new():
    def book(yellow: int, last: int) -> Version:
        return version(sheet_of({"A1": "a", f"A{yellow}": Cell(style=1), f"A{last}": "b"}))

    assert changes_of(book(4, 6), book(5, 7)) == [f"lines >{rows(4, 4)}"]
    assert changes_of(book(3, 6), book(3, 7)) == [f"lines >{rows(6, 6)}"]


def test_sizes_and_merged_cells_also_tell_which_line_is_new():
    def book(last: int, **details: object) -> Version:
        return version(sheet_of({"A1": "a", f"A{last}": "b"}, **details))

    old = book(6, row_formats={4: RowFormat(height=40)})
    new = book(7, row_formats={5: RowFormat(height=40)})
    assert changes_of(old, new) == [f"lines >{rows(4, 4)}"]
    old, new = book(6, merged=[Area.parse("B3:C4")]), book(7, merged=[Area.parse("B4:C5")])
    assert changes_of(old, new) == [f"lines >{rows(3, 3)}"]
    wide = [sheet_of({"A1": 1, "F1": 2}, column_formats=[ColumnFormat(3, 3, 30.0)])]
    wide += [sheet_of({"A1": 1, "G1": 2}, column_formats=[ColumnFormat(4, 4, 30.0)])]
    assert changes_of(version(wide[0]), version(wide[1])) == [f"lines >{columns('C', 'C')}"]


def test_a_formula_that_should_have_moved_and_did_not():
    """Un programa que inserta la fila sin corregir las fórmulas: ahora apuntan a otra celda."""
    new = shifted(LEDGER, Shift(5, 1)) | {"D33": ("=SUM(D2:D31)", 90.0)}
    assert compared(LEDGER, new) == [f"lines >{rows(5, 5)}", "formula D32>D33"]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("=C2*2", "=$C2*2"),
        ("=SUM(C2:C5)", "=SUM(C2:C6)"),
        ("=SUM(C2:C5)", "=SUM(C2,C5)"),
        ("=C2", "=C2:C2"),
        ("=Hoja2!A1", "=Hoja1!A1"),
        ("=Hoja1:Hoja2!A1", "=Hoja1:Hoja2!A2"),
        ("=total", "=totales"),
        ('="C2"', '="C3"'),
    ],
)
def test_formulas_that_are_not_the_same(old, new):
    assert compared({"A1": (old, 1.0)}, {"A1": (new, 1.0)}) == ["formula A1>A1"]


def test_formulas_of_other_sheets_move_with_the_line():
    old = [sheet_of(LEDGER), sheet_of({"A1": ("=Hoja1!C10", 0.0), "A2": ("=C10", 0.0)})]
    new = [
        sheet_of(shifted(LEDGER, Shift(5, 1))),
        sheet_of({"A1": ("=Hoja1!C11", 0.0), "A2": ("=C10", 0.0)}),
    ]
    assert changes_of(version(*old), version(*new), 1) == []


def test_a_whole_column_written_in_two_ways_is_the_same():
    old = {"A1": ("=SUM(B$1:B$1048576)", 0.0), "A2": ("=SUM($A3:$XFD3)", 0.0)}
    new = {"A1": ("=SUM(B:B)", 0.0), "A2": ("=SUM(3:3)", 0.0)}
    assert compared(old, new) == []
    assert compared(old, {**new, "A1": ("=SUM(C:C)", 0.0)}) == ["formula A1>A1"]


def test_a_reference_to_several_sheets_does_not_move():
    old = [sheet_of({**LEDGER, "G1": ("=SUM(Hoja1:Hoja2!C10)", 0.0)}), sheet_of({"A1": 1})]
    new = [sheet_of(shifted(LEDGER, Shift(5, 1)) | {"G1": old[0].rows[1][7]}), old[1]]
    assert changes_of(version(*old), version(*new)) == [f"lines >{rows(5, 5)}"]


def test_a_name_that_looks_like_a_cell_is_not_moved():
    old = {**LEDGER, "G1": ("=ABCD20+XFE30", 0.0)}
    new = shifted(LEDGER, Shift(5, 1)) | {"G1": ("=ABCD20+XFE30", 0.0)}
    assert compared(old, new) == [f"lines >{rows(5, 5)}"]


def test_shared_formulas_are_compared_by_their_own_text():
    shared = Formula("A1*2", FormulaKind.SHARED, Area.parse("B1:B3"), 0)
    old = {"A1": 1, "A2": 2, "A3": 3, "B1": Cell(2.0, shared)}
    old |= {f"B{row}": Cell(None, Formula("", FormulaKind.SHARED, None, 0)) for row in (2, 3)}
    new = {"A1": 1, "A2": 2, "A3": 3, "B1": "=A1*2", "B2": "=A2*2", "B3": "=A1*2"}
    assert compared(old, new) == ["formula B3>B3"]


def test_what_a_matrix_writes_is_a_result():
    def book(second: float) -> dict[str, object]:
        array = Formula("C1:C2*2", FormulaKind.ARRAY, Area.parse("A1:A2"))
        return {"A1": Cell(2.0, array), "A2": second}

    assert compared(book(4.0), book(5.0)) == ["result A2>A2"]


def test_a_range_grows_with_its_table():
    def book(last: int, *, is_table: bool) -> Version:
        cells = {f"A{row}": row for row in range(2, last + 1)}
        cells |= {"A1": "Kg", "C1": (f"=SUM(A2:A{last})", 0.0), "D1": (f"=SUM(A3:A{last})", 0.0)}
        tables = [Table(Area(1, 1, last, 1), name="Tabla1")] if is_table else []
        return version(sheet_of(cells, tables=tables))

    assert changes_of(book(5, is_table=True), book(6, is_table=True)) == [
        "formula D1>D1",
        "value A6>A6",
    ]
    assert len(changes_of(book(5, is_table=False), book(6, is_table=False))) == 3


def painted(cells: dict[str, object], area: str, style: int) -> dict[str, object]:
    found = dict(cells)
    box = Area.parse(area)
    for row in range(box.top, box.bottom + 1):
        for column in range(box.left, box.right + 1):
            place = str(Area(row, column, row, column))
            found[place] = replace(cell_of(found.get(place)), style=style)
    return found


def test_equal_format_changes_side_by_side_are_one():
    assert compared(LEDGER, painted(LEDGER, "B3:C6", 1)) == ["format B3:C6>B3:C6 fill"]
    new = painted(painted(LEDGER, "B3:C6", 1), "H9", 2)
    assert compared(LEDGER, new) == ["format B3:C6>B3:C6 fill", "format H9>H9 font"]


def test_a_value_and_its_format_are_two_changes():
    new = painted(LEDGER, "C5", 1) | {"C5": Cell(9.0, style=1)}
    assert compared(LEDGER, new) == ["value C5>C5", "format C5>C5 fill"]


def test_the_same_format_with_another_number_is_not_a_change():
    kilos = CellStyle(number_format_id=164, number_format='0" kg"', number_format_is_builtin=False)
    old = version(sheet_of({"A1": Cell(1.0, style=1)}), styles=(CellStyle(), kilos))
    new = version(
        sheet_of({"A1": Cell(1.0, style=2)}),
        styles=(CellStyle(), BOLD, replace(kilos, number_format_id=170)),
    )
    assert changes_of(old, new) == []
    other = version(sheet_of({"A1": Cell(1.0)}))
    assert changes_of(old, other) == ["format A1>A1 number"]


def test_a_painted_row_or_column_is_one_change():
    old = sheet_of(LEDGER)
    new = sheet_of(painted(LEDGER, "A4:D4", 1), row_formats={4: RowFormat(style=1)})
    new.rows[4][6] = Cell(style=1)
    assert changes_of(version(old), version(new)) == [f"format {rows(4, 4)}>{rows(4, 4)} fill"]
    new = sheet_of(painted(LEDGER, "C1:D32", 2), column_formats=[ColumnFormat(3, 4, style=2)])
    whole = columns("C", "D")
    assert changes_of(version(old), version(new)) == [f"format {whole}>{whole} font"]


def test_a_painted_row_that_moved_is_not_a_change():
    old = sheet_of(painted(LEDGER, "A9:D9", 1), row_formats={9: RowFormat(style=1)})
    new = sheet_of(shifted(LEDGER, Shift(3, 1)), row_formats={10: RowFormat(style=1)})
    for column in range(1, 5):
        new.rows[10][column] = replace(new.rows[10][column], style=1)
    assert changes_of(version(old), version(new)) == [f"lines >{rows(3, 3)}"]


def test_the_font_of_a_piece_of_text():
    old = {"A1": Cell("dos palabras")}
    new = {"A1": Cell("dos palabras", runs=(TextRun("dos ", Font(bold=True)), TextRun("palabras")))}
    assert compared(old, new) == ["format A1>A1 font"]


def test_merged_cells():
    def book(*areas: str, row: int = 0) -> Version:
        cells = shifted(LEDGER, Shift(3, 1)) if row else LEDGER
        return version(sheet_of(cells, merged=[Area.parse(area) for area in areas]))

    assert changes_of(book("H2:I2"), book("H2:I2")) == []
    assert changes_of(book(), book("H2:I2")) == ["format H2:I2>H2:I2 merged"]
    assert changes_of(book("H2:I2"), book()) == ["format H2:I2>H2:I2 merged"]
    assert changes_of(book("H2:I2"), book("H2:J2")) == ["format H2:I2>H2:J2 merged"]
    assert changes_of(book("H5:I5"), book("H6:I6", row=1)) == [f"lines >{rows(3, 3)}"]


def sheet_changes(old: Version, new: Version) -> list[tuple[str, int | None, int | None]]:
    return [
        (item.kind.value, item.old, item.new) for item in compare_versions(old, new).sheet_changes
    ]


def test_sheets_that_come_go_and_change_place():
    ledger, notes, small = sheet_of(LEDGER), sheet_of({"A1": "nota"}), sheet_of({"C3": 5})
    old = version(("Libro", ledger), ("Notas", notes), ("Chica", small))
    assert sheet_changes(old, old) == []
    assert sheet_changes(old, version(("Libro", ledger), ("Chica", small))) == [
        ("removed", 1, None)
    ]
    new = version(
        ("Libro", ledger), ("Otra", sheet_of({"A1": 7})), ("Notas", notes), ("Chica", small)
    )
    assert sheet_changes(old, new) == [("added", None, 1)]
    new = version(("Chica", small), ("Libro", ledger), ("Notas", notes))
    assert sheet_changes(old, new) == [("moved", 2, 0)]
    new = version(("Libro", ledger), ("Notas", notes), ("Chica", small), hidden=("Notas",))
    assert sheet_changes(old, new) == [("visibility", 1, 1)]


def test_a_renamed_sheet_is_still_the_same():
    user = sheet_of({"A1": ("=Hoja1!A5", 0.0), "A2": ("=Hoja1!total", 0.0)})
    renamed = sheet_of({"A1": ("='Mes 1'!A5", 0.0), "A2": ("='Mes 1'!total", 0.0)})
    old = version(sheet_of(LEDGER), user)
    new = version(("Mes 1", sheet_of({**LEDGER, "B3": "Bodega"})), ("Hoja2", renamed))
    found = compare_versions(old, new)
    assert sheet_changes(old, new) == [("renamed", 0, 0)]
    assert [len(pair.differences) for pair in found.pairs] == [1, 0]


def test_two_sheets_with_nothing_in_common_are_not_a_renamed_one():
    old = version(("Uno", sheet_of({"A1": "a"})))
    new = version(("Dos", sheet_of({"A1": "b"})))
    assert sheet_changes(old, new) == [("removed", 0, None), ("added", None, 0)]


def test_a_big_sheet_with_a_changed_column_and_lines_in_between():
    """Más grande de lo que se compara todo con todo: las parejas salen de lo único."""
    size = 1500
    old = {f"A{row}": f"Clave {row}" for row in range(1, size)}
    old |= {f"B{row}": row % 7 for row in range(1, size)}
    new = shifted(old, Shift(700, 2), Shift(200, 1, deletes=True))
    new = {place: content + 1 if place[0] == "B" else content for place, content in new.items()}
    found = changes_of(version(sheet_of(old)), version(sheet_of(new)))
    assert [item for item in found if not item.startswith("value B")] == [
        f"lines {rows(200, 200)}>",
        f"lines >{rows(699, 700)}",
    ]
    assert len(found) == size - 2 + 2


def test_a_big_sheet_where_only_the_whole_line_is_unique():
    old = {f"A{row}": row % 28 for row in range(1, 700)}
    old |= {f"B{row}": 100 + row // 28 for row in range(1, 700)}
    new = shifted(old, Shift(2, 1, by_columns=True), Shift(300, 1))
    new |= {f"B{row}": 200 + row % 3 for row in range(1, 701)}
    assert compared(old, new) == [f"lines >{columns('B', 'B')}", f"lines >{rows(300, 300)}"]


def test_a_big_sheet_with_nothing_to_tell_its_lines_apart():
    old = {f"A{row}": row % 2 for row in range(1, 600)}
    new = {f"A{row}": 5 + row % 2 for row in range(1, 600)}
    assert len(compared(old, new)) == 599


def test_line_maps():
    moved = LineMap.of_pairs([(1, 1), (2, 2), (5, 3), (6, 6)], 100)
    assert moved.runs == (Run(1, 1, 2), Run(5, 3, 1), Run(6, 6, 95))
    assert [moved.line(number) for number in (2, 3, 5, 6, 100)] == [2, None, 3, 6, 100]
    assert moved.removed() == [(3, 4)]
    assert moved.inserted() == [(4, 5)]
    assert moved.span(3, 4) is None
    assert moved.span(2, 4) == (2, 2)
    assert moved.span(4, 6) == (3, 6)
    assert moved.span(4, 100) == (3, 100)
    assert moved.span(1, 100) == (1, 100)
    assert LineMap.of_pairs([(1, 3)], 100).span(1, 100) == (1, 100)
    assert LineMap.of_pairs([(3, 1)], 100).span(2, 100) == (1, 100)
    assert LineMap.of_pairs([], 100).is_identity


def test_increasing():
    assert increasing([]) == []
    assert increasing([3, 1, 2, 9, 4, 5]) == [1, 2, 4, 5]


def test_align_with_an_empty_side():
    line = frozenset({(1, 1)})
    assert align([], [line], 100).is_identity
    assert align([line], [], 100).is_identity


def test_the_kinds_are_the_ones_the_window_knows():
    assert [kind.value for kind in ChangeKind] == ["lines", "value", "formula", "result", "format"]
    assert len(StylePart) == 7
