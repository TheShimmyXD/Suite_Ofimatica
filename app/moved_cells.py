"""Qué fórmulas dejarían de leer lo mismo si el contenido de una celda pasa a otra."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from domain.formulas.areas import areas_in
from domain.formulas.inspection import formulas_in
from domain.formulas.translate import translate
from domain.sheets.cells import FormulaKind, Sheet
from domain.sheets.editing import EditError
from domain.sheets.references import Area, column_letters

Spot = tuple[int, int]


def check_moves(
    sheets: Mapping[int, Sheet], names: Mapping[int, str], index: int, moves: Mapping[Spot, Spot]
) -> None:
    """
    EditError si una fórmula del libro usa una de esas celdas sin la otra. Excel cambia esa
    fórmula, y a veces la deja en #REF!; la suite todavía no.
    """
    pairs = [(Area(*old, *old), Area(*new, *new)) for old, new in moves.items()]
    for other, sheet in sheets.items():
        for spot, text in _texts(sheet):
            for name, area in areas_in(text):
                is_here = other == index if name is None else _same(name, names[index])
                if not is_here:
                    continue
                for old, new in pairs:
                    if area.overlaps(old) != area.overlaps(new):
                        where = "" if other == index else f" de la hoja {names[other]}"
                        raise EditError(
                            f"Al combinar, el contenido de {old} pasaría a {new}, y la fórmula "
                            f"de {column_letters(spot[1])}{spot[0]}{where} usa una de las dos. "
                            f"Mueve antes ese contenido a {new}."
                        )


def _same(name: str, other: str) -> bool:
    return name.casefold() == other.casefold()


def _texts(sheet: Sheet) -> Iterator[tuple[Spot, str]]:
    """Cada fórmula de la hoja con su propio texto, también las de un grupo compartido."""
    firsts: dict[int | None, Spot] = {}
    found = list(formulas_in(sheet))
    for spot, formula, _ in found:
        if formula.kind is FormulaKind.SHARED and formula.text:
            firsts[formula.group] = spot
    for spot, formula, text in found:
        first = firsts.get(formula.group) if formula.kind is FormulaKind.SHARED else None
        if first is not None and first != spot:
            text = translate(text, spot[0] - first[0], spot[1] - first[1])
        yield spot, text
