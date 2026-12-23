"""Las fórmulas, los nombres y las reglas, contra lo que dejó Excel al insertar y borrar."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from domain.formulas.moving import drop_sheet, drop_table, quoted, shift_formula
from domain.formulas.moving_rules import shift_rule, shift_validation
from domain.sheets.references import Area, parse_cell
from domain.sheets.shifting import Shift

BANK = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "excel_structure.json").read_text("utf-8")
)
RX_CELL = re.compile(r"(Hoja\d) ([A-Z]+\d+)")
RX_FORMULA = re.compile(r"=(.*?)(?:\{([A-Z0-9:]+)\})? -> ")


def cases_of(book: str, *kinds: str) -> list[tuple[str, str]]:
    return [
        (book, case)
        for case, found in BANK[book]["cases"].items()
        if case.split()[1] in kinds and "error" not in found
    ]


FILTER_HEADER = Area.parse("B3:D3")
# Las reglas y las validaciones medidas están en Hoja1.
RULE_CASES = [c for c in cases_of("structure", "filas", "columnas") if c[1].startswith("Hoja1")]


def excel_result(book: str, case: str) -> dict[str, str]:
    """Todo lo que quedó en el libro: lo de antes con las diferencias puestas."""
    found = {**BANK[book]["base"], **BANK[book]["cases"][case]}
    return {place: text for place, text in found.items() if text is not None}


def shift_of(book: str, case: str) -> tuple[str, Shift]:
    sheet, what, first, count, verb = case.split()
    # Los datos de Tabla1, que en las dos muestras está en el mismo sitio y con totales en la 8.
    grows = (book, sheet) in {("table", "Hoja1"), ("structure", "Hoja3")}
    grows = grows and what == "filas" and verb == "insertar" and first in ("4", "8")
    body = Area.parse("B4:D7") if grows else None
    return sheet, Shift(int(first), int(count), verb == "borrar", what == "columnas", body)


def formulas_of(found: dict[str, str]) -> dict[tuple[str, str], str]:
    """Las fórmulas por hoja y celda."""
    return {
        cell.groups(): match[1]
        for place, text in found.items()
        if (cell := RX_CELL.fullmatch(place)) and (match := RX_FORMULA.match(text))
    }


INSERTED_IN_TABLE = [c for c in cases_of("table", "filas", "columnas") if "insertar" in c[1]]


@pytest.mark.parametrize(
    ("book", "case"), cases_of("structure", "filas", "columnas") + INSERTED_IN_TABLE
)
def test_formulas_are_left_as_excel_leaves_them(book, case):
    sheet, shift = shift_of(book, case)
    wanted, found = formulas_of(excel_result(book, case)), {}
    for (home, cell), text in formulas_of(BANK[book]["base"]).items():
        place = parse_cell(cell)
        place = shift.place(*place) if home == sheet else place
        if place is not None:
            spot = str(Area(*place, *place))
            found[home, spot] = shift_formula(text, shift, sheet, home)
    tables = {key for key, text in {**wanted, **found}.items() if "Tabla" in text}
    assert {k: v for k, v in found.items() if k not in tables and k[0] != "Hoja3"} == {
        k: v for k, v in wanted.items() if k not in tables and k[0] != "Hoja3"
    }


@pytest.mark.parametrize(("book", "case"), cases_of("structure", "filas", "columnas"))
def test_names_are_left_as_excel_leaves_them(book, case):
    sheet, shift = shift_of(book, case)
    wanted = {k: v for k, v in excel_result(book, case).items() if k.startswith("nombre")}
    for place, text in BANK[book]["base"].items():
        if place.startswith("nombre"):
            moved = shift_formula(text, shift, sheet, None, only_fixed=True)
            if (
                sheet == "Hoja1"
                and "_Filter" in place
                and shift.deletes
                and shift.area(FILTER_HEADER) is None
            ):
                # Sin su fila de encabezado no hay filtro, y Excel quita también su nombre.
                assert place not in wanted
            else:
                assert moved == wanted.get(place, "Hoja1!#REF!"), place


def rules_of(found: dict[str, str], kind: str) -> set[tuple[str, tuple[str, ...]]]:
    rules = set()
    for place, text in found.items():
        if place.startswith(f"Hoja1 {kind} "):
            whole = f"{place.rstrip(chr(39))}:{text}".removeprefix(f"Hoja1 {kind} ")
            areas, _, formulas = whole.replace(": ", "|", 1).partition("|")
            rules.add((" ".join(sorted(areas.split())), tuple(formulas.split(" ; "))))
    return rules


@pytest.mark.parametrize(
    "kind", ["regla cellIs", "regla expression", "regla duplicateValues", "regla dataBar"]
)
@pytest.mark.parametrize(("book", "case"), RULE_CASES)
def test_rules_are_split_as_excel_splits_them(book, case, kind):
    sheet, shift = shift_of(book, case)
    found = set()
    for areas, formulas in rules_of(BANK[book]["base"], kind):
        for part in shift_rule([Area.parse(a) for a in areas.split()], formulas, shift, sheet):
            found.add((" ".join(sorted(map(str, part.areas))), tuple(part.formulas)))
    assert found == rules_of(excel_result(book, case), kind)


@pytest.mark.parametrize("kind", ["validación list", "validación custom", "validación whole"])
@pytest.mark.parametrize(("book", "case"), RULE_CASES)
def test_validations_are_left_as_excel_leaves_them(book, case, kind):
    sheet, shift = shift_of(book, case)
    found = set()
    for areas, formulas in rules_of(BANK[book]["base"], kind):
        part = shift_validation([Area.parse(a) for a in areas.split()], formulas, shift, sheet)
        if part:
            found.add((" ".join(sorted(map(str, part.areas))), tuple(part.formulas)))
    assert found == rules_of(excel_result(book, case), kind)


@pytest.mark.parametrize(
    ("case", "order"),
    [(f"Hoja{i} hojas {i} 1 borrar", ["Hoja1", "Hoja2", "Hoja3"]) for i in (1, 2, 3)],
)
def test_deleting_a_sheet_breaks_the_same_references(case, order):
    sheet = case.split()[0]
    wanted = formulas_of(excel_result("structure", case))
    for (home, cell), text in formulas_of(BANK["structure"]["base"]).items():
        if home != sheet:
            moved = drop_sheet(text, sheet, order)
            if sheet == "Hoja3":
                moved = drop_table(moved, "Tabla1")
            assert moved == wanted[home, cell]


@pytest.mark.parametrize(
    ("case", "gone"),
    [
        ("Hoja1 filas 3 6 borrar", None),
        ("Hoja1 columnas 2 3 borrar", None),
        ("Hoja1 columnas 3 1 borrar", ["Monto"]),
        ("Hoja1 columnas 4 1 borrar", ["Doble"]),
    ],
)
def test_deleting_a_table_or_its_columns_breaks_the_same_references(case, gone):
    sheet, shift = shift_of("table", case)
    wanted = formulas_of(excel_result("table", case))
    for (home, cell), text in formulas_of(BANK["table"]["base"]).items():
        if home == "Hoja2":
            moved = drop_table(shift_formula(text, shift, sheet, home), "Tabla1", gone)
            assert moved == wanted[home, cell]


@pytest.mark.parametrize(
    ("text", "wanted"),
    [
        ("SUM('Hoja 1'!B5:B7)", "SUM('Hoja 1'!B6:B8)"),
        ("SUM('hoja 1'!b5)", "SUM('hoja 1'!b6)"),
        ("[1]Hoja1!B5+'[1]Hoja 1'!B5", "[1]Hoja1!B5+'[1]Hoja 1'!B5"),
        ("LOG10(B5)+ABC123X+Venta5.B5", "LOG10(B6)+ABC123X+Venta5.B5"),
        ('Ventas[B5]&"B5"', 'Ventas[B5]&"B5"'),
        ("SUM(B9:B5)", "SUM(B10:B6)"),
        ("ABD12345678+XFE9", "ABD12345678+XFE9"),
    ],
)
def test_only_real_references_move(text, wanted):
    assert shift_formula(text, Shift(5, 1), "Hoja 1", "Hoja 1") == wanted


@pytest.mark.parametrize(
    ("name", "wanted"),
    [("Hoja1", "Hoja1!"), ("Hoja 1", "'Hoja 1'!"), ("D'Or", "'D''Or'!"), ("AB12", "'AB12'!"),
     ("R1C1", "'R1C1'!"), ("2026", "'2026'!"), ("Hoja 1:Hoja3", "'Hoja 1:Hoja3'!")],
)  # fmt: skip
def test_sheet_names_are_quoted_when_needed(name, wanted):
    assert quoted(name) == wanted


def test_a_block_is_cut_only_if_part_of_it_changes():
    block = Area(5, 2, 7, 2)
    inserted = [first for first in range(1, 10) if Shift(first, 1).cuts(block)]
    deleted = [first for first in range(1, 10) if Shift(first, 1, deletes=True).cuts(block)]
    assert (inserted, deleted) == ([6, 7], [5, 6, 7])
    assert not Shift(4, 4, deletes=True).cuts(block)
    assert Shift(6, 9, deletes=True).cuts(block)
