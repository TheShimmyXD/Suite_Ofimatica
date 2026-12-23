"""
Las reglas de formato y las validaciones cuando se copian celdas y se pegan en otro sitio.

Medido en el Excel 2024 del autor (tests/fixtures/excel_copying.json). A diferencia de cortar, la
fórmula de cada celda pegada es siempre la de la regla, copiada: solo cambia dónde se aplica.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from domain.formulas.cutting_rules import joined
from domain.formulas.moving_rules import first_cell
from domain.formulas.translate import copy_formula
from domain.sheets.pasting import Landing
from domain.sheets.references import Area


def landed(areas: Sequence[Area], landings: Sequence[Landing]) -> list[Area]:
    """Dónde queda pegado lo que se copió de esos rangos."""
    found = (landing.moved(area) for landing in landings for area in areas)
    return joined([area for area in found if area is not None])


def uncovered(areas: Sequence[Area], covered: Sequence[Area]) -> list[Area]:
    """Lo que queda de esos rangos al pegar encima. Los que no se tocan salen igual."""
    found = list(areas)
    for box in covered:
        found = [piece for area in found for piece in _outside(area, box)]
    return found if found == list(areas) else joined(found)


def extends(areas: Sequence[Area], pasted: Sequence[Area]) -> bool:
    """
    Si lo pegado de una regla la alarga en vez de crear otra: cuando ya la tenía, o cuando queda
    con las mismas columnas y justo encima o debajo. Al lado, no. Importa en las barras y los
    repetidos, que comparan todas las celdas de su regla.
    """
    if all(any(area.contains(new) for area in areas) for new in pasted):
        return True
    return len(pasted) == 1 and any(
        (area.left, area.right) == (new.left, new.right)
        and new.top <= area.bottom + 1
        and area.top <= new.bottom + 1
        for area in areas
        for new in pasted
    )


def rebased(formulas: Sequence[str], old: Sequence[Area], new: Sequence[Area]) -> list[str]:
    """Las fórmulas de una regla, escritas para la primera celda de sus rangos nuevos."""
    (top, left), (row, column) = first_cell(old), first_cell(new)
    if (top, left) == (row, column):
        return list(formulas)
    return [copy_formula(text, row - top, column - left, wraps=True) for text in formulas]


def _outside(area: Area, box: Area) -> Iterator[Area]:
    """El rango sin lo que tapa box: hasta cuatro trozos."""
    hole = area.meeting(box)
    if hole is None:
        yield area
        return
    if hole.top > area.top:
        yield Area(area.top, area.left, hole.top - 1, area.right)
    if hole.bottom < area.bottom:
        yield Area(hole.bottom + 1, area.left, area.bottom, area.right)
    if hole.left > area.left:
        yield Area(hole.top, area.left, hole.bottom, hole.left - 1)
    if hole.right < area.right:
        yield Area(hole.top, hole.right + 1, hole.bottom, area.right)
