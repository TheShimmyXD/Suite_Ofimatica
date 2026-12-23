"""
Las reglas de formato y las validaciones cuando se corren las celdas a las que se aplican.

Su fórmula está escrita para la primera celda; las demás la usan como si fuera copiada. Al correr
filas, dos celdas de la misma regla pueden dejar de tener la misma: Excel parte la regla.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from domain.formulas.moving import relative_key, relative_lines, shift_formula
from domain.formulas.translate import translate
from domain.sheets.references import Area
from domain.sheets.shifting import Shift


@dataclass(frozen=True, slots=True)
class RulePart:
    """Un trozo de la regla: dónde queda y sus fórmulas, escritas para su primera celda."""

    areas: list[Area]
    formulas: list[str]


def first_cell(areas: Sequence[Area]) -> tuple[int, int]:
    """La celda para la que está escrita la fórmula de una regla."""
    return min(area.top for area in areas), min(area.left for area in areas)


def shift_rule(
    areas: Sequence[Area], formulas: Sequence[str], shift: Shift, sheet: str
) -> list[RulePart]:
    """Una regla de formato de la hoja que cambia. Ninguna parte es que se borró entera."""
    top, left = first_cell(areas)
    pieces = []
    for area in areas:
        for piece in _pieces(area, formulas, shift, top, left):
            if moved := shift.formatted_area(piece):
                texts = _formulas_at(formulas, piece, moved, shift, sheet, top, left)
                pieces.append((moved, texts))
    return grouped_parts(pieces, lambda areas: _joined(areas, shift.by_columns))


def grouped_parts(
    pieces: Sequence[tuple[Area, list[str]]], join: Callable[[list[Area]], list[Area]]
) -> list[RulePart]:
    """
    Los trozos de una regla, cada uno con sus fórmulas escritas para su primera celda, juntos los
    que tienen la misma. join une los que quedan seguidos.
    """
    groups: dict[tuple[str, ...], list[tuple[Area, list[str]]]] = {}
    for area, texts in pieces:
        key = tuple(relative_key(text, area.top, area.left) for text in texts)
        groups.setdefault(key, []).append((area, texts))
    found = []
    for same in groups.values():
        joined = join([area for area, _ in same])
        row, column = first_cell(joined)
        area, texts = same[0]
        try:
            formed = [translate(text, row - area.top, column - area.left) for text in texts]
        except ValueError:
            # Escrita para la primera celda se saldría de la hoja: cada trozo va por su cuenta.
            found += [RulePart([area], texts) for area, texts in same]
            continue
        found.append(RulePart(joined, formed))
    return found


def shift_validation(
    areas: Sequence[Area], formulas: Sequence[str], shift: Shift, sheet: str
) -> RulePart | None:
    """Una validación de la hoja que cambia: Excel no la parte, manda su primera celda."""
    top, left = first_cell(areas)
    kept = [(area, moved) for area in areas if (moved := shift.formatted_area(area))]
    if not kept:
        return None
    old, new = min(kept, key=lambda pair: (pair[1].top, pair[1].left))
    return RulePart(
        [moved for _, moved in kept], _formulas_at(formulas, old, new, shift, sheet, top, left)
    )


def _formulas_at(
    formulas: Sequence[str],
    old: Area,
    new: Area,
    shift: Shift,
    sheet: str,
    top: int,
    left: int,
) -> list[str]:
    """Las fórmulas de la primera celda que queda del rango, ya corridas."""
    # Si las primeras se borran, la que queda primera es la que seguía.
    row, column = old.top, old.left
    if shift.deletes and shift.first <= shift.lines(old)[0] <= shift.last:
        row, column = (row, shift.last + 1) if shift.by_columns else (shift.last + 1, column)
    found = []
    for text in formulas:
        try:
            own = translate(text, row - top, column - left)
        except ValueError:
            own = text
        found.append(shift_formula(own, shift, sheet, sheet))
    return found


def _pieces(area: Area, formulas: Sequence[str], shift: Shift, top: int, left: int) -> list[Area]:
    """El rango cortado donde una referencia relativa empieza o deja de pasar por el cambio."""
    base = left if shift.by_columns else top
    marks = {shift.first, shift.last + 1}
    cuts = {shift.first, shift.last + 1} if shift.deletes else {shift.first}
    for text in formulas:
        for line in relative_lines(text, shift.by_columns):
            # Un rango que pierde su última fila cambia una antes que una celda.
            cuts |= {mark - (line - base) + step for mark in marks for step in (0, 1)}
    first, last = shift.lines(area)
    starts = [first, *sorted(cut for cut in cuts if first < cut <= last)]
    ends = [start - 1 for start in starts[1:]] + [last]
    if shift.by_columns:
        return [Area(area.top, a, area.bottom, b) for a, b in zip(starts, ends, strict=True)]
    return [Area(a, area.left, b, area.right) for a, b in zip(starts, ends, strict=True)]


def _joined(areas: Sequence[Area], by_columns: bool) -> list[Area]:
    """Une los trozos seguidos, para no partir más que Excel."""
    found: list[Area] = []
    for area in areas:
        last = found[-1] if found else None
        if last is None:
            follows = False
        elif by_columns:
            same = (last.top, last.bottom) == (area.top, area.bottom)
            follows = same and last.right + 1 == area.left
        else:
            same = (last.left, last.right) == (area.left, area.right)
            follows = same and last.bottom + 1 == area.top
        if follows:
            found[-1] = Area(last.top, last.left, area.bottom, area.right)
        else:
            found.append(area)
    return found
