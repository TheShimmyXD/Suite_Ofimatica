"""Cambia el formato de un rango y lo combina o lo separa, como los botones de Excel."""

from __future__ import annotations

from dataclasses import replace

from app.book_content import BookContent, independent
from app.line_format import format_lines
from app.moved_cells import check_moves
from domain.sheets.editing import EditError, own_formula
from domain.sheets.formatting import (
    FormatChange,
    find_number_format,
    grown_over_merged,
    reformatted,
    reformatted_runs,
)
from domain.sheets.history import Change
from domain.sheets.lines import has_whole_columns, has_whole_rows
from domain.sheets.merging import Merge, planned_merge
from domain.sheets.references import Area
from domain.sheets.row_height import border_pixels
from domain.sheets.styles import CellStyle
from services.ooxml.styles_reader import BUILTIN_FORMATS
from services.ooxml.workbook_reader import styles_part


def format_cells(content: BookContent, index: int, area: Area, change: FormatChange) -> Change:
    """
    Cambia el formato de un rango, con las combinadas que toque enteras. EditError si algo
    del cambio no es válido. El contenido no se toca.
    """
    content.check_has_cells(index)
    change.check()
    if styles_part(content.package) is None:
        raise EditError("El libro no guarda formatos y no se le pueden poner.")
    sheet, old_styles, number = content.sheet(index), content.info.styles, None
    if change.number_format is not None:
        own = content.info.number_formats
        number = find_number_format(change.number_format, own, BUILTIN_FORMATS)
        if not number.is_builtin:
            formats = {**own, number.number: number.code}
            content.info = replace(content.info, number_formats=formats)
    if has_whole_columns(area) or has_whole_rows(area):
        return format_lines(content, index, area, change, number)

    def style_at(row: int, column: int) -> CellStyle:
        return old_styles[sheet.style_at(row, column)]

    area = grown_over_merged(sheet, area)
    found = reformatted(area, style_at, change, number)
    rows = {row + step for row, _ in found for step in (-1, 0, 1)} - {0}
    borders = {row: border_pixels(sheet, row, old_styles) for row in rows}
    before, after = content.restyle(index, found)
    # Los tramos de un texto llevan su propia letra: el cambio también les llega, aunque el
    # estilo de la celda ya fuera el pedido.
    for row, column, cell in [item for item in sheet.cells_in(area) if item[2].runs]:
        spot, runs = (row, column), reformatted_runs(cell.runs, change)
        if runs != cell.runs:
            before.setdefault(spot, cell)
            sheet.rows[row][column] = after[spot] = replace(cell, runs=runs)
            content.track(index, {spot: before[spot]})
    heights = {}
    if change.font is not None or change.size is not None or change.wrap is not None:
        heights = content.refit(index, sorted({row for row, _ in before}))
    elif change.borders is not None:
        heights = content.shift_rows(index, borders)
    return content.made(index, before, after, heights)


def merge_cells(content: BookContent, index: int, area: Area, kind: Merge) -> Change:
    """
    Combina o separa un rango como los botones de Excel. EditError si toca una tabla o una
    matriz, o si una fórmula usa la celda cuyo contenido pasa a la esquina.
    """
    content.check_has_cells(index)
    sheet, styles = content.sheet(index), content.info.styles

    def style_at(row: int, column: int) -> CellStyle:
        return styles[sheet.style_at(row, column)]

    plan = planned_merge(sheet, area, kind, style_at)
    if plan.moves:
        names = {i: info.name for i, info in enumerate(content.info.sheets) if info.has_cells}
        check_moves({i: content.sheet(i) for i in names}, names, index, plan.moves)
    area, old_merged = plan.area, tuple(sheet.merged)
    rows = {*range(max(area.top - 1, 1), area.bottom + 2)} - plan.refit
    borders = {row: border_pixels(sheet, row, styles) for row in rows if plan.styles}
    cells = {spot: (None, None) for spot in [*plan.cleared, *plan.moves]}
    for old, new in plan.moves.items():
        cells[new] = (own_formula(sheet, *old) or sheet.cell(*old).value, None)
    # Sin combinadas mientras se escribe: dentro de una no se puede.
    content.set_merged(index, plan.merged[: len(plan.merged) - len(plan.new)])
    try:
        before = content.write_cells(index, cells)
    except EditError:
        content.set_merged(index, old_merged)
        raise
    for old, new in plan.moves.items():
        # Una fórmula que la suite no calcula sigue con el último resultado de Excel.
        moved = before[old]
        sheet.rows[new[0]][new[1]] = replace(sheet.cell(*new), value=moved.value, runs=moved.runs)
    old_cells, _ = content.restyle(index, plan.styles)
    before = {**old_cells, **before}
    content.set_merged(index, plan.merged)
    after = {spot: independent(sheet, *spot) for spot in before}
    heights = content.refit(index, sorted(plan.refit), plan.new)
    heights = {**heights, **content.shift_rows(index, borders)}
    made = content.made(index, before, after, heights)
    return replace(
        made,
        before=replace(made.before, merged=old_merged),
        after=replace(made.after, merged=tuple(plan.merged)),
        area=area,
    )
