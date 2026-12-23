"""Los nombres de las hojas y las fórmulas que las nombran, contra lo que dejó Excel."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import pytest

from domain.formulas.areas import areas_in
from domain.formulas.moving import (
    point_to_copy,
    quoted,
    rename_sheet,
    rename_table,
    reorder_sheets,
    shift_formula,
    uses_sheet,
)
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from domain.sheets.sheet_names import check_sheet_name, copy_name, place_after
from domain.sheets.shifting import Shift

BANK = json.loads((Path(__file__).parents[1] / "fixtures" / "excel_sheets.json").read_text("utf-8"))
NAMES = BANK["names"]
RX_FORMULA = re.compile(r"=(.*?) -> ")
# Hojas que Excel nombra sin comillas.
EMOJI, EURO = "\U0001f600", "a\u20ac"
# Un salto de línea o un tabulador: Excel lo admite si llega por programa, y aquí no se escriben.
NOT_ALLOWED_HERE = ("a\nb", "a\tb")
CASES = [
    (book, case)
    for book in ("sheets", "structure", "table")
    for case, found in BANK[book]["cases"].items()
    if "error" not in found and re.search("> (nombre|mover|copiar)", case)
]


@pytest.mark.parametrize("name", [name for name in NAMES if name not in NOT_ALLOWED_HERE])
def test_a_name_is_allowed_if_excel_allows_it(name):
    others = ["Hoja2", "Hoja3", "Hoja4", "Hoja5"]
    if isinstance(NAMES[name], str):
        with pytest.raises(EditError):
            check_sheet_name(name, others)
    else:
        check_sheet_name(name, others)


@pytest.mark.parametrize("name", NOT_ALLOWED_HERE)
def test_a_name_has_only_one_line(name):
    with pytest.raises(EditError):
        check_sheet_name(name, [])


@pytest.mark.parametrize("name", [n for n, found in NAMES.items() if not isinstance(found, str)])
def test_what_excel_quotes_is_quoted_and_what_it_writes_is_read(name):
    """Unas comillas de más no estorban; unas de menos cambian lo que dice la fórmula."""
    written = NAMES[name][1].removeprefix("=")
    if written.startswith("'"):
        assert quoted(name) + "B2" == written
    assert rename_sheet(written, name, "Otra") == "Otra!B2"
    assert list(areas_in(written)) == [(name, Area.parse("B2"))]


def formulas_of(found: dict[str, str | None]) -> dict[str, str]:
    """Las fórmulas de las celdas y los nombres; lo que Excel escribe como A1:A1048576, sin filas."""
    texts = {
        place: text if place.startswith("nombre ") else match[1]
        for place, text in found.items()
        if text and (place.startswith("nombre ") or (match := RX_FORMULA.match(text)))
    }
    return {k: re.sub(r"([A-Z]+)1:([A-Z]+)1048576\b", r"\1:\2", t) for k, t in texts.items()}


def home_of(place: str, order: list[str]) -> str | None:
    """La hoja de una celda o de un nombre propio; None si es un nombre del libro."""
    text = place.removeprefix("nombre ")
    ends = "." if text != place else " "
    longest_first = sorted(order, key=len, reverse=True)
    return next((name for name in longest_first if text.startswith(name + ends)), None)


def after(
    formulas: dict[str, str], order: list[str], hidden: set[str], step: str, tables: dict[str, str]
):
    """Las fórmulas y las hojas tras un paso, con las reglas de domain."""
    sheet, what, *more = step.split(" > ")
    if what == "nombre":
        (new,) = more
        renamed = {
            (
                re.sub(re.escape(sheet), lambda _: new, k, count=1)
                if home_of(k, order) == sheet
                else k
            ): (rename_sheet(text, sheet, new))
            for k, text in formulas.items()
        }
        return renamed, [new if name == sheet else name for name in order]
    if what == "mover":
        moved = [name for name in order if name != sheet]
        moved.insert(int(more[0]) - 1, sheet)
        return {k: reorder_sheets(t, sheet, order, moved) for k, t in formulas.items()}, moved
    if what != "copiar":
        hidden |= {sheet} if what == "ocultar" else set()
        return formulas, order
    copy = copy_name(sheet, order)
    found = dict(formulas)
    for place, text in formulas.items():
        home, new = home_of(place, order), point_to_copy(text, sheet, copy)
        for old_table, new_table in tables.items():
            new = rename_table(new, old_table, new_table)
        if home == sheet:
            found[place.replace(sheet, copy, 1)] = new
        elif home is None and uses_sheet(text, sheet, order):
            found.setdefault(f"nombre {copy}.{place.removeprefix('nombre ')}", new)
    place = place_after([name in hidden for name in order], order.index(sheet))
    return found, [*order[:place], copy, *order[place:]]


@pytest.mark.parametrize(("book", "case"), CASES)
def test_formulas_and_names_are_left_as_excel_leaves_them(book, case):
    base, changes = BANK[book]["base"], BANK[book]["cases"][case]
    formulas, order = formulas_of(base), base["hojas"].split(", ")
    if case.count("copiar") == 2 and book == "table":
        pytest.skip("el número de la segunda tabla copiada depende de la sesión de Excel")
    # El número que Excel le pone a cada tabla copiada; aquí solo importa quién la nombra.
    renamed = {
        next(old for old in ("Tabla1", "Tabla2", "Tabla3") if new.startswith(old)): new
        for new in re.findall(r"tabla (Tabla\d\d)", " ".join(changes))
    }
    hidden: set[str] = set()
    for step in case.split(" ;; "):
        formulas, order = after(formulas, order, hidden, step, renamed)
    wanted = {k: v for k, v in {**base, **changes}.items() if v is not None}
    assert ", ".join(order) == wanted["hojas"]
    assert formulas == formulas_of(wanted)


@pytest.mark.parametrize(
    ("name", "taken", "wanted"),
    [
        ("Hoja1", ["Hoja1"], "Hoja1 (2)"),
        ("Hoja1", ["Hoja1", "HOJA1 (2)"], "Hoja1 (3)"),
        ("Mes(9)", ["Mes(9)"], "Mes(10)"),
        ("a" * 31, ["a" * 31], "a" * 27 + " (2)"),
        (EMOJI * 15, [EMOJI * 15], EMOJI * 13 + " (2)"),
    ],
)
def test_the_copy_takes_the_next_free_name(name, taken, wanted):
    assert copy_name(name, taken) == wanted


def test_a_sheet_named_like_a_table_is_not_the_table():
    assert (
        rename_table("Tabla1!A1+SUM(Tabla1[Monto])", "tabla1", "T_2") == "Tabla1!A1+SUM(T_2[Monto])"
    )


def test_rows_of_a_sheet_with_an_emoji_do_not_move_those_of_this_one():
    text = f"{EMOJI}!B5+{EURO}!B5+B5"
    assert shift_formula(text, Shift(1, 1), "Hoja1", "Hoja1") == f"{EMOJI}!B5+{EURO}!B5+B6"
    assert shift_formula(text, Shift(1, 1), EMOJI, "Hoja1") == f"{EMOJI}!B6+{EURO}!B5+B5"


def test_a_long_word_with_accents_is_read_at_once():
    start = time.perf_counter()
    assert rename_sheet("ñ" * 5000 + "(1)", "Hoja1", "Otra") == "ñ" * 5000 + "(1)"
    assert time.perf_counter() - start < 1
