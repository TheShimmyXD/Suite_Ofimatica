"""Copiar formato: qué deja la brocha en lo que se elige después, como en Excel.

No es un pegado de formatos: lo elegido se llena siempre entero, aunque no sea múltiplo de lo
copiado, y lo que sobra del patrón se recorta. Medido en tests/fixtures/excel_dragging.json.
"""

from __future__ import annotations

from itertools import product

from domain.sheets.cells import Sheet
from domain.sheets.editing import EditError
from domain.sheets.pasting import Copied, PasteKind, PastePlan, planned_paste
from domain.sheets.references import Area

MERGED = "Con celdas combinadas, el formato se copia a un área del mismo tamaño."

# De qué filas o columnas sale una parte y a cuáles va: primera y última de cada una.
Part = tuple[tuple[int, int], tuple[int, int]]


def planned_brush(origin: Sheet, source: Area, sheet: Sheet, target: Area) -> PastePlan:
    """
    El formato de source, de la hoja origin, en el área elegida de sheet. Una sola celda recibe
    todo lo copiado. Las filas que esconde un filtro también. EditError si no se puede.
    """
    is_one = (target.top, target.left) == (target.bottom, target.right)
    parts = [
        (Area(top, left, bottom, right), Area(to_top, to_left, to_bottom, to_right))
        for ((top, bottom), (to_top, to_bottom)), ((left, right), (to_left, to_right)) in product(
            _parts((source.top, source.bottom), (target.top, target.bottom)),
            _parts((source.left, source.right), (target.left, target.right)),
        )
    ]
    if is_one or len(parts) == 1:
        area = source if is_one else parts[0][0]
        return planned_paste(Copied(origin, area), sheet, target, PasteKind.FORMATS)
    if origin.merged_in(source) or sheet.merged_in(target):
        raise EditError(MERGED)
    plan = PastePlan(target, list(sheet.merged))
    for area, there in parts:
        part = planned_paste(Copied(origin, area), sheet, there, PasteKind.FORMATS)
        plan.cells |= part.cells
        plan.landings += part.landings
    return plan


def _parts(source: tuple[int, int], target: tuple[int, int]) -> list[Part]:
    """Lo copiado, las veces que quepa entero, y al final la parte que falte."""
    size = source[1] - source[0] + 1
    whole, rest = divmod(target[1] - target[0] + 1, size)
    found = [(source, (target[0], target[0] + whole * size - 1))] if whole else []
    if rest:
        found.append(((source[0], source[0] + rest - 1), (target[1] - rest + 1, target[1])))
    return found
