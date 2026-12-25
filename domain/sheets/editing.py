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


def set_cell(
    sheet: Sheet,
    row: int,
    column: int,
    content: Value | Formula,
    style: int | None = None,
    blocks: list[Area] | None = None,
) -> set[tuple[int, int]]:
    """
    Pone un valor o una fórmula; None borra el contenido. Sin style conserva el que tenía.

    blocks son las de blocks_of, si ya se tienen: buscarlas recorre la hoja entera.

    Devuelve las posiciones que cambiaron: puede haber más de una si la celda era la que
    guardaba la fórmula de un grupo compartido.
    """
    _check_position(sheet, row, column, blocks_of(sheet) if blocks is None else blocks)
    _check_content(content, Area(row, column, row, column))
    old = sheet.cell(row, column)
    if old is None and content is None:
        return set()
    changed = {(row, column)}
    formula = old.formula if old is not None else None
    is_plain = isinstance(content, Formula) and content.kind is FormulaKind.NORMAL
    if is_plain and formula is not None and formula.kind is FormulaKind.ARRAY:
        # Guardada como una corriente, Excel le daría otro resultado.
        raise EditError("Todavía no se puede cambiar una fórmula matricial; sí borrarla.")
    # Solo la primera celda del grupo trae el texto: sin ella, las demás lo perderían.
    if formula is not None and formula.kind is FormulaKind.SHARED and formula.text:
        changed |= split_group(sheet, row, column)
    if style is None:
        style = sheet.style_at(row, column)
    if isinstance(content, Formula):
        cell = Cell(None, content, style)
    else:
        cell = Cell(float(content) if _is_number(content) else content, None, style)
    sheet.rows.setdefault(row, {})[column] = cell
    return changed


def shared_group(sheet: Sheet, row: int, column: int) -> dict[tuple[int, int], Cell]:
    """Las celdas cuya fórmula depende de esta: su grupo, si es la que guarda el texto."""
    cell = sheet.cell(row, column)
    formula = cell.formula if cell else None
    if formula is None or formula.kind is not FormulaKind.SHARED or not formula.text:
        return {}
    return {
        (r, c): other
        for r, c, other in sheet.cells_in(formula.area or Area(1, 1, 0, 0))
        if other.formula is not None
        and other.formula.kind is FormulaKind.SHARED
        and other.formula.group == formula.group
    }


def rejoin_groups(sheet: Sheet, originals: dict[tuple[int, int], Cell | None]) -> None:
    """
    Vuelve a unir las fórmulas compartidas que se separaron y que ya están como al principio.

    originals son las celdas que cambiaron, como estaban. Un grupo del que cambió la celda que
    guarda el texto se une entero o no se une.
    """
    groups: dict[int | None, dict[tuple[int, int], Cell]] = {}
    for spot, cell in originals.items():
        if cell and cell.formula and cell.formula.kind is FormulaKind.SHARED:
            groups.setdefault(cell.formula.group, {})[spot] = cell
    for group, cells in groups.items():
        first = next((spot for spot, cell in cells.items() if cell.formula.text), None)
        whole = first is not None
        if first is None:
            first = _first_of_group(sheet, group)
            if first is None:
                continue
        text = (cells.get(first) or sheet.rows[first[0]][first[1]]).formula.text
        back = {}
        for spot, cell in cells.items():
            now = sheet.cell(*spot)
            own = Formula(translate(text, spot[0] - first[0], spot[1] - first[1]))
            if now is not None and now.style == cell.style and now.formula in (own, cell.formula):
                back[spot] = replace(cell, value=now.value)
        if whole and len(back) < len(cells):
            continue
        for (row, column), cell in back.items():
            sheet.rows[row][column] = cell


def _first_of_group(sheet: Sheet, group: int | None) -> tuple[int, int] | None:
    """La celda que guarda el texto de un grupo compartido."""
    for row, cells in sheet.rows.items():
        for column, cell in cells.items():
            found = cell.formula
            if found and found.kind is FormulaKind.SHARED and found.text and found.group == group:
                return row, column
    return None


def group_firsts(sheet: Sheet) -> dict[int | None, tuple[int, int]]:
    """Por grupo compartido, la celda que guarda su texto."""
    return {
        cell.formula.group: (row, column)
        for row, cells in sheet.rows.items()
        for column, cell in cells.items()
        if cell.formula and cell.formula.kind is FormulaKind.SHARED and cell.formula.text
    }


def own_formula(
    sheet: Sheet,
    row: int,
    column: int,
    firsts: dict[int | None, tuple[int, int]] | None = None,
) -> Formula | None:
    """
    La fórmula de una celda con su propio texto, también si es de un grupo compartido. firsts
    son los de group_firsts, si ya se tienen: buscarlos recorre la hoja.
    """
    cell = sheet.cell(row, column)
    if cell is None or cell.formula is None or cell.formula.kind is not FormulaKind.SHARED:
        return cell.formula if cell else None
    if cell.formula.text:
        return Formula(cell.formula.text)
    group = cell.formula.group
    first = _first_of_group(sheet, group) if firsts is None else firsts.get(group)
    if first is None:
        return None
    text = sheet.rows[first[0]][first[1]].formula.text
    return Formula(translate(text, row - first[0], column - first[1]))


def _check_position(sheet: Sheet, row: int, column: int, blocks: list[Area]) -> None:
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
    for area in blocks:
        if area.overlaps(spot) and (area.top, area.left) != (area.bottom, area.right):
            raise EditError(f"No se puede cambiar parte de la matriz {area}.")


def blocks_of(sheet: Sheet) -> list[Area]:
    """Áreas que se calculan juntas: matrices y tablas de datos."""
    kinds = (FormulaKind.ARRAY, FormulaKind.DATA_TABLE)
    return [
        cell.formula.area
        for cells in sheet.rows.values()
        for cell in cells.values()
        if cell.formula is not None and cell.formula.kind in kinds and cell.formula.area
    ]


def _check_content(content: Value | Formula, spot: Area) -> None:
    if isinstance(content, Formula):
        # Una matriz que cabe en su celda está completa: se mueve al ordenar.
        is_whole = content.kind is FormulaKind.ARRAY and content.area == spot
        if not (is_whole or content.kind is FormulaKind.NORMAL) or not content.text.strip():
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


def split_group(sheet: Sheet, row: int, column: int) -> set[tuple[int, int]]:
    """
    Da su propia fórmula a las celdas que dependen de esta, si guarda el texto de un grupo
    compartido. Los valores no cambian.
    """
    changes, cell = {}, sheet.cell(row, column)
    master = cell.formula if cell else None
    for (other_row, other_column), cell in shared_group(sheet, row, column).items():
        if (other_row, other_column) == (row, column):
            continue
        try:
            text = translate(master.text, other_row - row, other_column - column)
        except ValueError as exc:
            raise EditError(f"No se puede separar la fórmula compartida: {exc}.") from exc
        changes[other_row, other_column] = replace(cell, formula=Formula(text))
    for (other_row, other_column), cell in changes.items():
        sheet.rows[other_row][other_column] = cell
    return set(changes)
