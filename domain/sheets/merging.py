"""
Combina y separa celdas como lo hace Excel.

Medido en tests/fixtures/excel_formats.json, con el Excel 2024 del autor.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import Enum

from domain.sheets.cells import FormulaKind, Sheet
from domain.sheets.editing import EditError, blocks_of
from domain.sheets.fonts import measure
from domain.sheets.formatting import FormatChange, Styles, grown_over_merged, reformatted
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.styles import Border, CellStyle, Side

StyleAt = Callable[[int, int], CellStyle]
Spot = tuple[int, int]

_CENTER, _GENERAL = FormatChange(horizontal="center"), FormatChange(horizontal="general")
# Por lado: el que lo toca desde la celda vecina, y cuántas filas y columnas hay hasta ella.
_FACING = {
    "left": ("right", 0, -1),
    "right": ("left", 0, 1),
    "top": ("bottom", -1, 0),
    "bottom": ("top", 1, 0),
}


class Merge(Enum):
    """Los botones de Excel. CENTER separa si el rango ya toca una combinada."""

    MERGE = "merge"
    CENTER = "center"
    ACROSS = "across"
    SPLIT = "split"


@dataclass(slots=True)
class MergePlan:
    """
    Lo que hay que cambiar en la hoja: sus combinadas, los estilos distintos, qué celdas se
    vacían y qué contenido pasa a la esquina. refit son las filas que Excel vuelve a medir.
    """

    area: Area
    merged: list[Area]
    new: list[Area] = field(default_factory=list)
    styles: Styles = field(default_factory=dict)
    cleared: list[Spot] = field(default_factory=list)
    moves: dict[Spot, Spot] = field(default_factory=dict)
    refit: set[int] = field(default_factory=set)


def planned_merge(sheet: Sheet, area: Area, kind: Merge, style_at: StyleAt) -> MergePlan:
    """EditError si el rango toca una tabla o una matriz: Excel tampoco deja."""
    area = grown_over_merged(sheet, area)
    touched = sheet.merged_in(area)
    plan = MergePlan(area, [item for item in sheet.merged if item not in touched])
    if kind is Merge.SPLIT or (kind is Merge.CENTER and touched):
        if kind is Merge.CENTER:
            for item in touched:
                plan.styles |= reformatted(item, style_at, _GENERAL)
        return plan
    if kind is Merge.MERGE and touched == [area]:
        plan.merged = list(sheet.merged)
        return plan
    parts = [area]
    if kind is Merge.ACROSS:
        rows = range(area.top, area.bottom + 1)
        parts = [Area(row, area.left, row, area.right) for row in rows]
    plan.new = [part for part in parts if (part.top, part.left) != (part.bottom, part.right)]
    if not plan.new and kind is Merge.CENTER:
        plan.styles = reformatted(area, style_at, _CENTER)
    _check_place(sheet, plan.new)
    for part in plan.new:
        _merge(sheet, part, style_at, kind is Merge.CENTER, plan)
    plan.merged += plan.new
    return plan


def _check_place(sheet: Sheet, parts: list[Area]) -> None:
    blocks = blocks_of(sheet) if parts else []
    for part in parts:
        if any(table.area.overlaps(part) for table in sheet.tables):
            raise EditError("No se pueden combinar celdas de una tabla.")
        for block in blocks:
            if block.overlaps(part) and (block.top, block.left) != (block.bottom, block.right):
                raise EditError(f"No se pueden combinar celdas de la matriz {block}.")


def _merge(sheet: Sheet, part: Area, style_at: StyleAt, centered: bool, plan: MergePlan) -> None:
    corner = (part.top, part.left)
    filled = [
        (row, column)
        for row, column, cell in sheet.cells_in(part)
        if cell.value is not None or cell.formula is not None
    ]
    # Queda lo primero que haya, por filas, y todas toman el estilo de esa celda.
    source = filled[0] if filled else corner
    if source != corner:
        formula = sheet.cell(*source).formula
        if formula is not None and formula.kind in (FormulaKind.ARRAY, FormulaKind.DATA_TABLE):
            raise EditError("Todavía no se puede mover una fórmula matricial al combinar.")
        plan.moves[source] = corner
        plan.refit.add(source[0])
    plan.cleared += filled[1:]
    style = style_at(*source)
    if centered:
        only = Area(*source, *source)
        style = reformatted(only, style_at, _CENTER).get(source, style)
    outline = _outline(part, style_at)
    line = measure(style.font).line
    for row in range(part.top, part.bottom + 1):
        for column in range(part.left, part.right + 1):
            old, new = style_at(row, column), style
            if outline is not None:
                new = replace(style, border=_edges(style.border, outline, part, row, column))
            if new != old:
                plan.styles[row, column] = new
            if measure(old.font).line > line:
                plan.refit.add(row)


def _outline(part: Area, style_at: StyleAt) -> dict[str, Side] | None:
    """
    La línea de cada lado: la que tenga si es la misma en todo su largo, o ninguna. None si por
    fuera no hay líneas: ahí Excel no toca los bordes.
    """
    rows, columns = range(part.top, part.bottom + 1), range(part.left, part.right + 1)
    spots = {
        "left": [(row, part.left) for row in rows],
        "right": [(row, part.right) for row in rows],
        "top": [(part.top, column) for column in columns],
        "bottom": [(part.bottom, column) for column in columns],
    }
    found, has_lines = {}, False
    for side, places in spots.items():
        lines = {_line(style_at, row, column, side) for row, column in places}
        has_lines |= any(line.style is not None for line in lines)
        found[side] = lines.pop() if len(lines) == 1 else Side()
    return found if has_lines else None


def _line(style_at: StyleAt, row: int, column: int, side: str) -> Side:
    """La línea que se ve en ese lado: la de la celda o, si no tiene, la de su vecina."""
    own = getattr(style_at(row, column).border, side)
    facing, down, right = _FACING[side]
    row, column = row + down, column + right
    if own.style is not None or not (1 <= row <= MAX_ROW and 1 <= column <= MAX_COLUMN):
        return own
    return getattr(style_at(row, column).border, facing)


def _edges(border: Border, outline: dict[str, Side], part: Area, row: int, column: int) -> Border:
    on_edge = {
        "left": column == part.left,
        "right": column == part.right,
        "top": row == part.top,
        "bottom": row == part.bottom,
    }
    return replace(border, **{side: outline[side] if on_edge[side] else Side() for side in outline})
