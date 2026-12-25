"""
Ordena las filas de una lista como Excel. Medido en excel_sorting.json (sorts y headings).

Las filas ocultas no se mueven, ni a mano ni por un filtro. Las celdas van con su formato y su
fórmula; los bordes, los altos, las reglas y las validaciones se quedan donde están.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from domain.formulas.translate import copy_formula
from domain.sheets.cells import Cell, CellError, FormulaKind, Sheet, Value
from domain.sheets.editing import EditError, blocks_of, group_firsts, own_formula
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.styles import CellStyle
from domain.sheets.surroundings import surrounding_area
from domain.sheets.text_order import text_order

# Hasta qué fila de la lista mira Excel para saber si la primera es el encabezado.
_HEADING_ROWS = 3


@dataclass(frozen=True, slots=True)
class SortKey:
    """Por qué columna de la hoja se ordena, y hacia dónde."""

    column: int
    descends: bool = False


@dataclass(slots=True)
class SortPlan:
    """
    Cómo queda la lista. area son las filas que se ordenan, sin el encabezado; came_from dice de
    qué fila viene cada una de las que cambian, y cells, qué celda va en cada sitio. looks es el
    aspecto de las que llegan a un sitio con otros bordes: el suyo, con los bordes del sitio.
    """

    area: Area
    came_from: dict[int, int] = field(default_factory=dict)
    cells: dict[tuple[int, int], Cell | None] = field(default_factory=dict)
    looks: dict[tuple[int, int], CellStyle] = field(default_factory=dict)


def planned_sort(
    sheet: Sheet,
    area: Area,
    keys: Sequence[SortKey],
    styles: Sequence[CellStyle],
    *,
    has_heading: bool,
    exact: bool = False,
) -> SortPlan:
    """Ordena el área por esas columnas, la primera manda. EditError si Excel tampoco lo deja."""
    area = with_content(sheet, area)
    if any(not area.left <= key.column <= area.right for key in keys) or not keys:
        raise EditError("Se ordena por una columna de la lista elegida.")
    body = replace(area, top=area.top + 1) if has_heading else area
    plan = SortPlan(body)
    if body.top > body.bottom:
        return plan
    _check_can_move(sheet, body)
    rows = [row for row in range(body.top, body.bottom + 1) if not sheet.is_row_hidden(row)]
    ordered = _ordered(sheet, rows, keys, exact)
    plan.came_from = {row: old for row, old in zip(rows, ordered, strict=True) if row != old}
    firsts = group_firsts(sheet)
    for row, old in plan.came_from.items():
        columns = {
            c for r in (row, old) for c in sheet.rows.get(r, {}) if body.left <= c <= body.right
        }
        for column in columns:
            plan.cells[row, column] = _moved(sheet, (old, column), row, firsts)
            look, here = (styles[sheet.style_at(r, column)] for r in (old, row))
            if look.border != here.border:
                plan.looks[row, column] = replace(look, border=here.border)
    return plan


def list_around(sheet: Sheet, area: Area, styles: Sequence[CellStyle]) -> tuple[Area, bool]:
    """
    Qué lista ordena o filtra Excel con esa área elegida, y si su primera fila es el encabezado.
    Con una sola celda, o una combinada, es el bloque que la rodea.
    """
    if (area.top, area.left) == (area.bottom, area.right) or area in sheet.merged:
        area = surrounding_area(sheet, area)
    return area, has_heading(sheet, area, styles)


def wider_list(sheet: Sheet, area: Area) -> Area | None:
    """
    La lista de la que se eligió una sola columna, en varias filas: ahí Excel pregunta si se
    ordena entera, porque el resto de cada fila se quedaría atrás. Con dos columnas ya no pregunta.
    """
    area = with_content(sheet, area)
    if area.left != area.right or area.top == area.bottom or area in sheet.merged:
        return None
    if any(table.area.contains(area) for table in sheet.tables):
        return None
    if all(cell.value is None for _, _, cell in sheet.cells_in(area)):
        return None
    around = surrounding_area(sheet, area)
    return around if around.left < around.right else None


def has_heading(sheet: Sheet, area: Area, styles: Sequence[CellStyle]) -> bool:
    """
    Si Excel toma la primera fila por encabezado: es de otro tipo (texto sobre números, por
    ejemplo) o se ve distinta que las dos siguientes. Un borde solo cuenta en toda la fila.
    """
    below = range(area.top + 1, min(area.top + _HEADING_ROWS, area.bottom + 1))
    columns = range(area.left, area.right + 1)
    for row in below:
        looks = [
            (styles[sheet.style_at(area.top, c)], styles[sheet.style_at(row, c)]) for c in columns
        ]
        if any(_without_border(top) != _without_border(under) for top, under in looks):
            return True
        if all(top.border != under.border for top, under in looks):
            return True
        kinds = [(_is_text(sheet, area.top, c), _is_text(sheet, row, c)) for c in columns]
        if any(None not in pair and pair[0] != pair[1] for pair in kinds):
            return True
    return False


def _ordered(sheet: Sheet, rows: list[int], keys: Sequence[SortKey], exact: bool) -> list[int]:
    """Las filas en su orden nuevo. Las que empatan siguen como estaban."""
    for key in reversed(keys):
        values = {row: _value(sheet, row, key.column) for row in rows}
        # Las vacías van al final en los dos sentidos.
        filled = [row for row in rows if values[row] is not None]
        order = _order_of(values, exact)
        rows = [
            *sorted(filled, key=order, reverse=key.descends),
            *(row for row in rows if values[row] is None),
        ]
    return rows


def _order_of(values: dict[int, Value], exact: bool) -> Callable[[int], tuple]:
    """De menor a mayor: números, textos, FALSO, VERDADERO y errores, que empatan entre sí."""

    def order(row: int) -> tuple:
        value = values[row]
        if isinstance(value, CellError):
            return (3,)
        if isinstance(value, bool):
            return 2, value
        if isinstance(value, str):
            return 1, text_order(value, exact=exact)
        return 0, value

    return order


def _moved(
    sheet: Sheet, source: tuple[int, int], row: int, firsts: dict[int | None, tuple[int, int]]
) -> Cell | None:
    """La celda de otra fila como queda en esta, con su fórmula corrida."""
    old, column = source
    cell, style = sheet.cell(old, column), sheet.style_at(old, column)
    if cell is None:
        return Cell(style=style) if style != sheet.band_style(row, column) else None
    formula = own_formula(sheet, old, column, firsts)
    if formula is None:
        return cell
    text = copy_formula(formula.text, row - old, 0, sorts=True)
    area = Area(row, column, row, column) if formula.kind is FormulaKind.ARRAY else formula.area
    return replace(cell, formula=replace(formula, text=text, area=area))


def _check_can_move(sheet: Sheet, body: Area) -> None:
    for block in blocks_of(sheet):
        if block.overlaps(body) and (block.top, block.left) != (block.bottom, block.right):
            raise EditError("No se puede cambiar una parte de una matriz.")
    for table in sheet.tables:
        if any(fixed.overlaps(body) for fixed in table.fixed_areas()):
            raise EditError("El encabezado y los totales de una tabla no se ordenan.")
    merged = sheet.merged_in(body)
    if not merged:
        return
    # Todas de una fila, y las mismas en cada una: si no, al moverse se mezclarían.
    sizes = {(area.bottom - area.top, area.right - area.left) for area in merged}
    height = body.bottom - body.top + 1
    covered = len(merged) * (merged[0].right - merged[0].left + 1)
    is_even = len(sizes) == 1 and merged[0].top == merged[0].bottom
    if not (is_even and all(map(body.contains, merged)) and covered == height * _width(body)):
        raise EditError("Para ordenar, todas las celdas combinadas deben tener el mismo tamaño.")


def with_content(sheet: Sheet, area: Area) -> Area:
    """Unas filas o columnas enteras, solo hasta donde hay celdas."""
    used = sheet.used_area()
    if used is None:
        return area
    if area.left == 1 and area.right == MAX_COLUMN:
        area = replace(area, right=max(used.right, 1))
    if area.top == 1 and area.bottom == MAX_ROW:
        area = replace(area, bottom=max(used.bottom, 1))
    return area


def _value(sheet: Sheet, row: int, column: int) -> Value:
    cell = sheet.cell(row, column)
    return cell.value if cell else None


def _is_text(sheet: Sheet, row: int, column: int) -> bool | None:
    value = _value(sheet, row, column)
    return None if value is None else isinstance(value, str)


def _without_border(style: CellStyle) -> CellStyle:
    return replace(style, border=CellStyle().border)


def _width(area: Area) -> int:
    return area.right - area.left + 1
