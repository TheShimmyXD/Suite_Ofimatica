"""Pega y rellena en una hoja del libro abierto, como un cambio que se puede deshacer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial

from app.annotations import Annotations
from app.book_content import BookContent, independent
from app.pasted_notes import copied_notes, with_notes
from domain.formulas.areas import areas_in
from domain.sheets.brushing import planned_brush
from domain.sheets.cells import Cell, FormulaKind, Sheet
from domain.sheets.editing import EditError
from domain.sheets.filling import FillKind, left_out, planned_fill, planned_repeat
from domain.sheets.history import Cells, Change, Snapshot
from domain.sheets.pasting import Copied, Extra, PasteKind, PastePlan, planned_paste
from domain.sheets.references import Area
from domain.sheets.row_height import border_pixels
from domain.sheets.surroundings import reach_below
from services.files.workbook_files import WorkbookFileError
from services.ooxml.package import Package, PackageError
from services.ooxml.sheet_tail import changed_extras
from services.ooxml.structure.pasted_parts import Carrying, carry_parts
from services.ooxml.workbook_reader import FILTER_NAME, read_defined_names


@dataclass(frozen=True, slots=True)
class Paste:
    """
    De dónde se copia (source, en la hoja sheet) y cómo se pega. turns es trasponer; is_brush,
    copiar formato: solo formatos, en todo lo elegido aunque no sea múltiplo de lo copiado.
    """

    sheet: int
    source: Area
    kind: PasteKind = PasteKind.ALL
    turns: bool = False
    is_brush: bool = False


def paste_cells(
    content: BookContent, annotations: Annotations, index: int, target: Area, paste: Paste
) -> Change:
    """
    Pega en el área elegida de una hoja, todo o nada. EditError si Excel no lo deja o si la
    suite todavía no puede.
    """
    content.check_has_cells(index)
    content.check_has_cells(paste.sheet)
    sheet, source, kind = content.sheet(index), content.sheet(paste.sheet), paste.kind
    copied = Copied(source, paste.source, bool(filtered_areas(content, paste.sheet)))
    is_filtered = bool(filtered_areas(content, index))
    if paste.is_brush:
        kind = PasteKind.FORMATS
        plan = planned_brush(source, paste.source, sheet, target)
    else:
        plan = planned_paste(
            copied, sheet, target, kind, turns=paste.turns, is_filtered=is_filtered
        )
    carrying = Carrying(plan.landings, kind.extras)
    package = _carried(content, paste.sheet, index, carrying)
    if Extra.NOTES not in kind.extras:
        return put_plan(content, index, plan, kind, package)
    notes = copied_notes(annotations, paste.sheet, index, plan.landings)
    add_notes = partial(with_notes, annotations, index, notes=notes) if notes else None
    return put_plan(content, index, plan, kind, package, add_notes)


def fill_cells(
    content: BookContent, index: int, source: Area, target: Area, kind: FillKind = FillKind.NORMAL
) -> Change:
    """Arrastra el controlador desde lo elegido (source) hasta target. EditError si no se puede."""
    content.check_has_cells(index)
    sheet, styles = content.sheet(index), content.info.styles
    tables = {table.name: table.columns for _, table in content.tables()}
    is_filtered = bool(filtered_areas(content, index))
    plan = planned_fill(sheet, source, target, styles, kind, tables, is_filtered=is_filtered)
    carrying = Carrying(plan.landings, kind.extras, is_fill=True)
    return put_plan(content, index, plan, kind.pasted, _carried(content, index, index, carrying))


def fill_below(content: BookContent, index: int, source: Area) -> Change:
    """Doble clic en el controlador: rellena hasta donde termina el bloque de alrededor."""
    content.check_has_cells(index)
    is_filtered = bool(filtered_areas(content, index))
    target = reach_below(content.sheet(index), source, is_filtered=is_filtered)
    if target is None:
        return Change(index, Snapshot({}), Snapshot({}))
    return fill_cells(content, index, source, target)


def clear_beyond(content: BookContent, index: int, source: Area, kept: Area) -> Change:
    """
    Arrastrar el controlador hacia adentro: borra el contenido de lo elegido que queda fuera de
    kept, y todo si es lo mismo. Los formatos quedan, y lo que esconde un filtro también.
    """
    content.check_has_cells(index)
    sheet, is_filtered = content.sheet(index), bool(filtered_areas(content, index))
    cells = {
        (row, column): (None, None)
        for row, column, cell in sheet.cells_in(left_out(source, kept))
        if (cell.value is not None or cell.formula is not None)
        and not (is_filtered and sheet.is_row_hidden(row))
    }
    return replace(content.change_cells(index, cells), area=kept)


def repeat_first(content: BookContent, index: int, area: Area, *, is_down: bool) -> Change:
    """Ctrl+D, o Ctrl+J sin is_down: copia la primera fila o columna en las demás."""
    content.check_has_cells(index)
    is_filtered = bool(filtered_areas(content, index))
    plan = planned_repeat(content.sheet(index), area, is_down=is_down, is_filtered=is_filtered)
    carrying = Carrying(plan.landings, FillKind.NORMAL.extras, is_fill=True)
    return put_plan(content, index, plan, PasteKind.ALL, _carried(content, index, index, carrying))


def _carried(content: BookContent, source: int, target: int, carrying: Carrying) -> Package:
    """El paquete con lo que llevan encima las celdas pegadas. Todavía no es el del libro."""
    sheets = content.info.sheets
    try:
        return carry_parts(content.package, sheets[source].part, sheets[target].part, carrying)
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo pegar en {sheets[target].name}: {exc}.") from exc


def put_plan(
    content: BookContent,
    index: int,
    plan: PastePlan,
    kind: PasteKind,
    package: Package,
    add_notes: Callable[[Package], Package] | None = None,
    *,
    is_sort: bool = False,
) -> Change:
    """
    Escribe lo planeado, todo o nada, y mide otra vez las filas que cambian de alto. package es
    el del libro con las reglas, las validaciones y los enlaces ya puestos. add_notes pone las
    notas, que van al final: el sitio de sus cajas depende de esos altos. is_sort es que las filas
    cambian de orden: las matrices de una celda van con la suya, y ningún alto cambia.
    """
    sheet = content.sheet(index)
    old_merged, styles = tuple(sheet.merged), content.info.styles
    rows = {row + step for row, _ in plan.cells for step in (-1, 0, 1)} - {0}
    borders = {row: border_pixels(sheet, row, styles) for row in rows} if kind.has_formats else {}
    before = {spot: independent(sheet, *spot) for spot in plan.cells}
    if kind is not PasteKind.FORMATS:
        # Sin combinadas mientras se escribe: dentro de una no se puede.
        content.set_merged(index, [])
        cleared: Cells = {}
        try:
            if is_sort:
                arrays = {spot: (None, None) for spot in plan.cells if _is_array(sheet, spot)}
                cleared = content.write_cells(index, arrays)
            content.write_cells(index, {s: _written(cell) for s, cell in plan.cells.items()})
        except EditError:
            content.put_back(index, Snapshot(cleared, merged=old_merged))
            raise
    _finish(content, index, sheet, plan.cells)
    content.set_merged(index, plan.merged)
    before = {spot: old for spot, old in before.items() if old != independent(sheet, *spot)}
    after = {spot: independent(sheet, *spot) for spot in before}
    fitted = {spot[0] for spot, old in before.items() if _changes_font(content, sheet, spot, old)}
    if kind is not PasteKind.FORMATS:
        fitted |= {*content.fitting_rows(sheet, before)}
    heights = {} if is_sort else content.refit(index, sorted(fitted))
    borders = {row: pixels for row, pixels in borders.items() if row not in heights}
    heights = {**heights, **content.shift_rows(index, borders)}
    made = content.made(index, before, after, heights)
    old_extras = new_extras = None
    if add_notes is not None:
        try:
            package = add_notes(package)
        except WorkbookFileError:
            content.put_back(index, replace(made.before, merged=old_merged))
            raise
    if package is not content.package:
        part = content.info.sheets[index].part
        old_extras, new_extras = changed_extras(content.package, package, part)
        content.change_extras(index, package)
    return replace(
        made,
        before=replace(made.before, merged=old_merged, extras=old_extras),
        after=replace(made.after, merged=tuple(plan.merged), extras=new_extras),
        area=plan.area,
    )


def filtered_areas(content: BookContent, index: int) -> list[Area]:
    """Los rangos con filtro que esconden alguna fila: los de la hoja y los de sus tablas."""
    sheet = content.sheet(index)
    found = [table.body for table in sheet.tables]
    for name in read_defined_names(content.package):
        if name.name == FILTER_NAME and name.sheet == index:
            found += [area for _, area in areas_in(name.text)]
    return [
        area
        for area in found
        if any(sheet.is_row_hidden(row) for row in range(area.top, area.bottom + 1))
    ]


def _changes_font(
    content: BookContent, sheet: Sheet, spot: tuple[int, int], old: Cell | None
) -> bool:
    """Si la celda, que era old, cambió de letra o de ajuste de texto: su fila se mide otra vez."""
    was = content.info.styles[old.style if old else sheet.band_style(*spot)]
    now = content.info.styles[sheet.style_at(*spot)]
    return (was.font, was.alignment.wrap) != (now.font, now.alignment.wrap)


def _is_array(sheet: Sheet, spot: tuple[int, int]) -> bool:
    cell = sheet.cell(*spot)
    return cell is not None and cell.formula is not None and cell.formula.kind is FormulaKind.ARRAY


def _written(cell: Cell | None) -> tuple:
    """Lo que se escribe en una celda y con qué estilo; None conserva el que tenía."""
    if cell is None:
        return None, None
    return cell.formula or cell.value, cell.style


def _finish(content: BookContent, index: int, sheet: Sheet, cells: dict) -> None:
    """
    Pone lo que escribir una celda no pone: los tramos de un texto, el estilo sin tocar la
    fórmula, y quita las que quedan vacías.
    """
    for (row, column), cell in cells.items():
        old = sheet.cell(row, column)
        if cell is None:
            sheet.rows.get(row, {}).pop(column, None)
        else:
            sheet.rows.setdefault(row, {})[column] = replace(
                old or Cell(), style=cell.style, runs=cell.runs
            )
        content.track(index, {(row, column): old})
