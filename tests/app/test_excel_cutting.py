"""Qué deja cortar y pegar en todo el libro, contra Excel (excel_copying.json)."""

from __future__ import annotations

import json
import re
from functools import cache

import pytest

from app.structure import StructureChange, cut_cells
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import Formula
from domain.sheets.editing import EditError
from domain.sheets.references import Area, column_letters, parse_cell
from paths import FIXTURES_DIR
from tests.fixtures.excel_copying import BANK, BOOKS, copying_summary
from tests.services.test_excel_copying import place, plain

BANKED = json.loads(BANK.read_text("utf-8"))
RX_CUT = re.compile(r"(\S+) x (\S+)")
# Escribir antes una fórmula: no una matriz, que la suite no escribe.
RX_WRITE = re.compile(r"([A-Z]+\d+) = =([^{]+)")
RX_RULE = re.compile(
    r"(regla(?: x14)? \w*|validación \w+) ?((?:[A-Z]+\d+(?:[:=][A-Z]+\d+)? ?)+): ?(.*)", re.DOTALL
)
RX_ARRAY = re.compile(r"\{([A-Z]+\d+:[A-Z]+\d+)\} \[")
RX_LIMIT = re.compile(r"\$[A-Z]+\$\d+|#REF!")
RX_CELL = re.compile(r"[A-Z]+\d+")


def _of(book: str, why: str, *names: str) -> dict[tuple[str, str], str]:
    return {(book, case): why for case in names}


_FROM_TABLE = "Excel deja en las celdas el aspecto que les daba la tabla"
_SPLIT_TABLE = "Excel rompe el encabezado o los totales de la tabla; la suite no deja"
_NOT_YET = "a otra hoja no van aún notas, tablas ni filtros"
# En qué se aparta la suite a sabiendas; cada una está en LIMITES.
DIFFERENT = {
    ("copying", "G2:H3 x G3"): "Excel separa la combinada que se tapa a sí misma",
    ("copying", "A1:H6 x A3"): "Excel separa la combinada que se tapa a sí misma",
    ("copying", "B5 x A3"): "Excel extiende la regla a B4, que no la tenía",
    (
        "structure",
        "6:6 x 30:30",
    ): "Excel estira un enlace de dos celdas y las formas que pasaban por la fila",
    **_of("table", _FROM_TABLE, "C5 x J5", "D5 x J5", "C4:C7 x J4", "B4:D4 x J4"),
}
REJECTED = {
    **_of("table", _SPLIT_TABLE, "B3 x J3", "B8:D8 x J8", "J3:L8 x B3", "J5 x B3", "D3 x D12"),
    **_of("table", _SPLIT_TABLE, "B3:D7 x J3", "J8 x C8"),
    **_of("table", _NOT_YET, "B3:D8 x Hoja2!J3"),
    **_of("structure", _NOT_YET, "B3:D9 x Hoja2!J3", "B2:C6 x Hoja2!J20", "B6 x Hoja2!J20"),
}


def cases() -> list[tuple[str, str]]:
    return [
        (name, case)
        for name in ("copying", "table", "structure")
        for case in BOOKS[name]
        for *steps, last in [case.split(" ;; ")]
        if RX_CUT.fullmatch(last) and all(RX_WRITE.fullmatch(step) for step in steps)
    ]


def meaning(found: dict[str, str | None]) -> dict[object, object]:
    """
    El resumen sin lo que solo es otra manera de escribir lo mismo: una regla es dónde se aplica,
    celda a celda, y sus fórmulas.
    """
    result: dict[object, object] = {}
    inside = {
        f"{sheet} {column_letters(column)}{row}"
        for sheet, text in ((key.partition(" ")[0], text or "") for key, text in found.items())
        if (array := RX_ARRAY.search(text))
        for row, column in spots(Area.parse(array[1]))[1:]
    }
    for key, text in found.items():
        sheet, _, rest = key.partition(" ")
        # Los resultados de una matriz se calculan aparte, y una celda sin nada es como si no.
        is_skipped = key in inside or key in ("elegido", "al frente") or rest == "pestaña"
        if text is None or text == " []" or is_skipped:
            continue
        if match := RX_RULE.fullmatch(f"{rest}:{text}"):
            kind, areas, formulas = match.groups()
            cells = frozenset(
                spot for area in areas.split() for spot in spots(Area.parse(area.replace("=", ":")))
            )
            formulas = plain(formulas.strip()).replace(f"{sheet}!", "")
            # Excel no guarda el límite de la barra del fixture.
            formulas = "" if RX_LIMIT.fullmatch(formulas) and "x14" in kind else formulas
            result[sheet, "regla" if kind.startswith("regla") else kind, cells, formulas] = True
        elif RX_CELL.fullmatch(rest):
            result[key] = plain(text).replace("uno dos", "unodos").replace(f"{sheet}!", "")
        else:
            result[key] = plain(text).replace(": fuera", ": enlace")
    return result


def merged(before: dict[str, str], banked: dict[str, str | None]) -> dict[str, str | None]:
    """Lo que dice el banco sobre el libro sin tocar."""
    # Excel lleva a la extensión x14 la regla que nombra otra hoja; escrita normal también vale.
    gone = {key.replace("regla x14", "regla expression") for key in banked}
    return {key: text for key, text in before.items() if key not in gone} | banked


def spots(area: Area) -> list[tuple[int, int]]:
    return [
        (row, column)
        for row in range(area.top, area.bottom + 1)
        for column in range(area.left, area.right + 1)
    ]


def summary(book: OpenWorkbook) -> dict[str, str]:
    return copying_summary(book.current_package())


@cache
def untouched(name: str) -> dict[str, str]:
    return summary(open_workbook(FIXTURES_DIR / f"{name}.xlsx"))


def cut(name: str, case: str) -> tuple[OpenWorkbook, OpenWorkbook, StructureChange | None]:
    book = open_workbook(FIXTURES_DIR / f"{name}.xlsx")
    *steps, last = case.split(" ;; ")
    for step in steps:
        spot, text = RX_WRITE.fullmatch(step).groups()
        book.change_cells(0, {parse_cell(spot): (Formula(text), None)})
    (sheet, source), (other, target) = map(place, RX_CUT.fullmatch(last).groups())
    names = [item.name for item in book.info.sheets]
    found, change = cut_cells(book, names.index(sheet), source, names.index(other), target)
    return book, found, change


@pytest.mark.parametrize(("name", "case"), cases())
def test_cut_book_is_as_in_excel(name: str, case: str) -> None:
    banked = BANKED[name][case]
    if (name, case) in DIFFERENT:
        pytest.skip(DIFFERENT[name, case])
    if "error" in banked or (name, case) in REJECTED:
        with pytest.raises(EditError):
            cut(name, case)
        return
    _, found, _ = cut(name, case)
    own, wanted = meaning(summary(found)), meaning(merged(untouched(name), banked))
    for step in case.split(" ;; ")[:-1]:
        # Al escribir la fórmula, Excel le puso además el formato de las celdas que lee.
        key = f"Hoja1 {RX_WRITE.fullmatch(step)[1]}"
        own[key], wanted[key] = own[key].partition(" [")[0], wanted[key].partition(" [")[0]
    assert own == wanted
