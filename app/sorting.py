"""Ordena las filas de una lista del libro abierto, como un cambio que se puede deshacer."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import partial

from app.annotations import Annotations
from app.book_content import BookContent
from app.pasted_notes import copied_notes, with_notes
from app.pasting import put_plan
from domain.sheets.cells import Cell, Sheet, Table
from domain.sheets.editing import EditError
from domain.sheets.history import Change, Snapshot
from domain.sheets.pasting import Extra, Landing, PasteKind, PastePlan
from domain.sheets.references import Area
from domain.sheets.sorting import SortKey, SortPlan, list_around, planned_sort
from services.files.workbook_files import WorkbookFileError
from services.ooxml.package import Package, PackageError
from services.ooxml.structure.pasted_parts import Carrying, carry_parts
from services.ooxml.structure.sort_state import SavedSort, filter_area, with_sort, with_table_sort


@dataclass(frozen=True, slots=True)
class SortOrder:
    """
    Qué lista se ordena y por qué columnas; la primera manda. in_filter es desde el filtro de la
    hoja: el orden queda anotado en él.
    """

    area: Area
    keys: Sequence[SortKey]
    has_heading: bool
    exact: bool = False
    in_filter: bool = False


def sort_rows(
    content: BookContent, annotations: Annotations, index: int, order: SortOrder
) -> Change:
    """Ordena como el cuadro de Excel, todo o nada. EditError si Excel tampoco lo deja."""
    content.check_has_cells(index)
    return _sorted(content, annotations, index, order)


def sort_by_cell(
    content: BookContent,
    annotations: Annotations,
    index: int,
    area: Area,
    active: tuple[int, int],
    *,
    descends: bool,
) -> Change:
    """
    Los botones de ordenar: busca la lista de lo elegido y la ordena por la columna de la celda
    activa. Si es la del filtro de la hoja, queda anotado en él. Dentro de una tabla, son todos
    sus datos.
    """
    content.check_has_cells(index)
    sheet = content.sheet(index)
    row, column = active
    table = next((table for table in sheet.tables if table.area.contains(area)), None)
    if table is not None:
        order = SortOrder(table.body, [SortKey(column, descends)], has_heading=False)
        first = min(row, table.body.bottom)
        made = _sorted(content, annotations, index, order, first=first, table=table)
        return replace(made, area=area)
    found, has_heading = list_around(sheet, area, content.info.styles)
    if not any(cell.value is not None for _, _, cell in sheet.cells_in(found)):
        raise EditError("Aquí no hay una lista para ordenar: elige una celda con datos.")
    in_filter = found == filter_area(content.package, content.info.sheets[index].part)
    order = SortOrder(found, [SortKey(column, descends)], has_heading, in_filter=in_filter)
    return replace(_sorted(content, annotations, index, order, first=row), area=area)


def _sorted(
    content: BookContent,
    annotations: Annotations,
    index: int,
    order: SortOrder,
    *,
    first: int | None = None,
    table: Table | None = None,
) -> Change:
    """
    first es desde qué fila anota Excel cada columna: la activa con el botón, y si no, la primera
    de la lista. table es la tabla en la que queda anotado, y no en la hoja.
    """
    sheet, info = content.sheet(index), content.info
    plan = planned_sort(
        sheet, order.area, order.keys, info.styles, has_heading=order.has_heading, exact=order.exact
    )
    body = plan.area
    if body.top > body.bottom:
        return Change(index, Snapshot({}), Snapshot({}))
    landings = _landings(annotations, index, plan)
    notes = copied_notes(annotations, index, index, landings)
    top = first or body.top - order.has_heading
    saved = SavedSort(
        body,
        [(Area(top, key.column, body.bottom, key.column), key.descends) for key in order.keys],
        order.exact,
    )
    part = info.sheets[index].part
    try:
        package = _with_links(content.package, part, landings)
        if table is None:
            package = with_sort(package, part, saved, in_filter=order.in_filter)
        else:
            package = with_table_sort(package, part, table.area, saved)
    except PackageError as exc:
        name = info.sheets[index].name
        raise WorkbookFileError(f"No se pudo ordenar en {name}: {exc}.") from exc
    pasted = PastePlan(order.area, list(sheet.merged), _styled(content, sheet, plan))
    add_notes = partial(with_notes, annotations, index, notes=notes) if notes else None
    return put_plan(content, index, pasted, PasteKind.ALL, package, add_notes, is_sort=True)


def _with_links(package: Package, part: str, landings: Sequence[Landing]) -> Package:
    return carry_parts(package, part, part, Carrying(landings, (Extra.LINKS,)))


def _landings(annotations: Annotations, index: int, plan: SortPlan) -> list[Landing]:
    """
    A dónde va cada fila que tiene notas o enlaces, y cuál llega a su sitio. Las demás no se
    miran: una lista puede tener miles.
    """
    found, body = annotations.of_sheet(index), plan.area
    marked = {note.row for note in found.notes}
    for link in found.links:
        if (inside := link.area.meeting(body)) is not None:
            marked |= {*range(inside.top, inside.bottom + 1)}
    return [
        Landing(Area(old, body.left, old, body.right), row, body.left)
        for row in range(body.top, body.bottom + 1)
        if (old := plan.came_from.get(row, row)) in marked or row in marked
    ]


def _styled(
    content: BookContent, sheet: Sheet, plan: SortPlan
) -> dict[tuple[int, int], Cell | None]:
    """Las celdas del plan, con el estilo de las que llegan a un sitio con otros bordes."""
    cells = dict(plan.cells)
    for spot, look in plan.looks.items():
        cell = cells[spot]
        base = cell.style if cell else sheet.band_style(*spot)
        cells[spot] = replace(cell or Cell(), style=content.add_style(base, look))
    return cells
