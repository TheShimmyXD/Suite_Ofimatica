"""
Las reglas de formato y las validaciones cuando se cortan celdas y se pegan en otro sitio.

Van con sus celdas. Medido en el Excel 2024 del autor (tests/fixtures/excel_copying.json): una
regla se parte donde sus celdas dejan de tener la misma fórmula; en una validación manda la
primera celda de cada rango.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from itertools import pairwise, product

from domain.formulas.cutting import Cut, cut_formula
from domain.formulas.moving import relative_lines
from domain.formulas.moving_rules import RulePart, first_cell, grouped_parts
from domain.formulas.translate import copy_formula
from domain.sheets.references import Area


@dataclass(slots=True)
class CutRule:
    """Lo que queda de una regla: en su hoja (kept) y en la otra donde se pegó (moved)."""

    kept: list[RulePart] = field(default_factory=list)
    moved: list[RulePart] = field(default_factory=list)


def clears_target(cut: Cut, source_areas: Sequence[Area]) -> bool:
    """
    Si lo pegado quita las reglas del destino. source_areas son los rangos con reglas, o con
    validaciones, de la hoja de donde se corta.

    Rarezas de Excel: una sola columna que no lleva ninguna deja las del destino, y desde otra
    hoja solo se quitan si aquella tiene alguna.
    """
    if not cut.is_same_sheet:
        return bool(source_areas)
    is_one_column = cut.source.left == cut.source.right
    return not is_one_column or any(area.overlaps(cut.source) for area in source_areas)


def cut_rule(
    areas: Sequence[Area],
    formulas: Sequence[str],
    cut: Cut,
    sheet: str,
    *,
    clears: bool,
    splits: bool = True,
) -> CutRule:
    """
    Una regla de la hoja sheet tras cortar y pegar. splits es partirla donde cambia su fórmula;
    una validación no se parte. clears es si pierde lo que queda debajo de lo pegado.
    """
    on_source, on_target = cut.is_on_source(sheet), cut.is_on_target(sheet)
    if on_target and cut.is_same_sheet and all(cut.target.contains(area) for area in areas):
        # La que queda tapada entera se va siempre.
        clears = True
    top, left = first_cell(areas)
    boxes = [cut.source] * on_source + [cut.target] * on_target
    texts = formulas if splits else ()
    row_steps = {line - top for text in texts for line in relative_lines(text, False)}
    column_steps = {line - left for text in texts for line in relative_lines(text, True)}
    read = cut.source, cut.target
    row_cuts = _read_cuts([(box.top, box.bottom) for box in read], row_steps)
    column_cuts = _read_cuts([(box.left, box.right) for box in read], column_steps)
    kept, moved, is_changed = [], [], False
    for area in areas:
        for piece in _pieces(area, [b for b in boxes if b.overlaps(area)], row_cuts, column_cuts):
            own = [copy_formula(text, piece.top - top, piece.left - left) for text in formulas]
            if on_source and cut.source.contains(piece):
                is_changed = True
                if cut.is_same_sheet:
                    texts = [cut_formula(text, cut, sheet, is_cut=True) for text in own]
                    kept.append((cut.moved(piece), texts))
                else:
                    # A otra hoja, Excel la lleva como si la copiara.
                    texts = [copy_formula(text, cut.rows, cut.columns) for text in own]
                    moved.append((cut.moved(piece), texts))
            elif clears and on_target and cut.target.contains(piece):
                is_changed = True
            else:
                texts = [
                    cut_formula(text, cut, sheet, keeps_covered=not cut.is_same_sheet)
                    for text in own
                ]
                is_changed = is_changed or texts != own
                kept.append((piece, texts))
    if not is_changed:
        return CutRule([RulePart(list(areas), list(formulas))])
    return CutRule(grouped_parts(kept, joined), grouped_parts(moved, joined))


def joined(areas: Sequence[Area]) -> list[Area]:
    """Los mismos rangos con los menos rectángulos que salen de unir los que se tocan."""
    found = list(areas)
    while True:
        count = len(found)
        found = _stacked(found)
        found = [_turned(area) for area in _stacked([_turned(area) for area in found])]
        if len(found) == count:
            return sorted(found, key=lambda area: (area.left, area.top))


def _stacked(areas: Sequence[Area]) -> list[Area]:
    """Une los que tienen las mismas columnas y van uno debajo del otro."""
    found: list[Area] = []
    for area in sorted(areas, key=lambda area: (area.left, area.right, area.top)):
        last = found[-1] if found else None
        if last and (last.left, last.right, last.bottom + 1) == (area.left, area.right, area.top):
            found[-1] = Area(last.top, last.left, area.bottom, area.right)
        else:
            found.append(area)
    return found


def _turned(area: Area) -> Area:
    return Area(area.left, area.top, area.right, area.bottom)


def _read_cuts(boxes: Sequence[tuple[int, int]], steps: set[int]) -> set[int]:
    """Las líneas donde lo que lee la fórmula, a esos pasos de la celda, entra o sale de boxes."""
    return {
        # Un rango que pierde su última línea cambia una antes que una celda.
        mark - step + more
        for (first, last), step in product(boxes, steps)
        for mark in (first, last + 1)
        for more in (0, 1)
    }


def _pieces(
    area: Area, boxes: Sequence[Area], row_cuts: set[int], column_cuts: set[int]
) -> Iterator[Area]:
    """El rango partido en esas líneas y donde entra o sale de boxes: lo cortado y lo tapado."""
    row_cuts = row_cuts | {line for box in boxes for line in (box.top, box.bottom + 1)}
    column_cuts = column_cuts | {line for box in boxes for line in (box.left, box.right + 1)}
    rows = [area.top, *sorted(c for c in row_cuts if area.top < c <= area.bottom), area.bottom + 1]
    columns = sorted(c for c in column_cuts if area.left < c <= area.right)
    columns = [area.left, *columns, area.right + 1]
    for (left, right), (top, bottom) in product(pairwise(columns), pairwise(rows)):
        yield Area(top, left, bottom - 1, right - 1)
