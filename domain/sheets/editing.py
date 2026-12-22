"""Cambia celdas de una hoja y rechaza lo que Excel tampoco deja, o dañaría el libro."""

from __future__ import annotations

import math
from dataclasses import replace

from domain.formulas.translate import translate
from domain.sheets.cells import Cell, Formula, FormulaKind, Sheet, Value
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

# Límites de Excel para el contenido de una celda.
MAX_TEXT = 32_767
MAX_FORMULA = 8_192


class EditError(ValueError):
    """La edición no se puede hacer. El mensaje se muestra tal cual."""


def set_cell(sheet: Sheet, row: int, column: int, content: Value | Formula) -> set[tuple[int, int]]:
    """
    Pone un valor o una fórmula conservando el estilo; None borra el contenido.

    Devuelve las posiciones que cambiaron: puede haber más de una si la celda era la que
    guardaba la fórmula de un grupo compartido.
    """
    _check_position(sheet, row, column)
    _check_content(content)
    old = sheet.cell(row, column)
    if old is None and content is None:
        return set()
    changed = {(row, column)}
    formula = old.formula if old is not None else None
    # Solo la primera celda del grupo trae el texto: sin ella, las demás lo perderían.
    if formula is not None and formula.kind is FormulaKind.SHARED and formula.text:
        changed |= _split_group(sheet, row, column, formula)
    style = sheet.style_at(row, column)
    if isinstance(content, Formula):
        cell = Cell(None, content, style)
    else:
        cell = Cell(float(content) if _is_number(content) else content, None, style)
    sheet.rows.setdefault(row, {})[column] = cell
    return changed


def _check_position(sheet: Sheet, row: int, column: int) -> None:
    if not (1 <= row <= MAX_ROW and 1 <= column <= MAX_COLUMN):
        raise EditError("Esa celda no existe en la hoja.")
    spot = Area(row, column, row, column)
    for area in sheet.merged_in(spot):
        if (row, column) != (area.top, area.left):
            raise EditError(f"La celda está dentro de la combinada {area}; edita la primera.")
    for table in sheet.tables:
        if any(area.overlaps(spot) for area in table.fixed_areas()):
            raise EditError(
                f"La celda es del encabezado o de los totales de la tabla {table.area}, "
                "que todavía no se pueden editar."
            )
    for area in _blocks(sheet):
        if area.overlaps(spot) and (area.top, area.left) != (area.bottom, area.right):
            raise EditError(f"No se puede cambiar parte de la matriz {area}.")


def _blocks(sheet: Sheet) -> list[Area]:
    """Áreas que se calculan juntas: matrices y tablas de datos."""
    kinds = (FormulaKind.ARRAY, FormulaKind.DATA_TABLE)
    return [
        cell.formula.area
        for cells in sheet.rows.values()
        for cell in cells.values()
        if cell.formula is not None and cell.formula.kind in kinds and cell.formula.area
    ]


def _check_content(content: Value | Formula) -> None:
    if isinstance(content, Formula):
        if content.kind is not FormulaKind.NORMAL or not content.text.strip():
            raise EditError("La fórmula está vacía o es de un tipo que no se puede escribir.")
        if len(content.text) >= MAX_FORMULA:
            raise EditError(f"La fórmula pasa de {MAX_FORMULA} caracteres.")
    elif isinstance(content, str) and len(content) > MAX_TEXT:
        raise EditError(f"El texto pasa de {MAX_TEXT} caracteres.")
    elif _is_number(content) and not math.isfinite(content):
        raise EditError("El número no es válido.")


def _is_number(content: object) -> bool:
    # bool es un int en Python, pero en una celda es otro tipo.
    return isinstance(content, int | float) and not isinstance(content, bool)


def _split_group(sheet: Sheet, row: int, column: int, master: Formula) -> set[tuple[int, int]]:
    """Da a cada celda del grupo su propia fórmula. Los valores no cambian."""
    changes = {}
    for other_row, other_column, cell in sheet.cells_in(master.area or Area(1, 1, 0, 0)):
        formula = cell.formula
        if formula is None or formula.kind is not FormulaKind.SHARED:
            continue
        if formula.group != master.group or (other_row, other_column) == (row, column):
            continue
        try:
            text = translate(master.text, other_row - row, other_column - column)
        except ValueError as exc:
            raise EditError(f"No se puede separar la fórmula compartida: {exc}.") from exc
        changes[other_row, other_column] = replace(cell, formula=Formula(text))
    for (other_row, other_column), cell in changes.items():
        sheet.rows[other_row][other_column] = cell
    return set(changes)
