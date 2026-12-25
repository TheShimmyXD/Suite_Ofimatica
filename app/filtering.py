"""Pone, cambia y quita el filtro de una hoja o de una tabla, como un cambio que se deshace."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from app.book_content import BookContent
from app.line_sizes import lines_change
from domain.sheets.cells import RowFormat, Table
from domain.sheets.editing import EditError
from domain.sheets.filter_values import FilterValues, filter_values
from domain.sheets.filtering import (
    ColumnFilter,
    OtherFilter,
    Seen,
    Test,
    as_saved,
    grown_below,
    planned_filter,
    seen_cell,
    test_of,
)
from domain.sheets.history import Change, Snapshot
from domain.sheets.lines import LineState, defaults_of
from domain.sheets.references import Area
from domain.sheets.sorting import list_around, with_content
from domain.sheets.styles import CellStyle
from services.files.workbook_files import WorkbookFileError
from services.ooxml.package import Package, PackageError
from services.ooxml.sheet_tail import changed_extras
from services.ooxml.structure.filter_state import (
    SavedFilter,
    read_filter,
    with_filter,
    without_filter,
)


@dataclass(frozen=True, slots=True)
class FilterPlace:
    """
    El filtro que toca una celda: el de su tabla si está en una, y si no, el de la hoja, que solo
    tiene uno. saved es None si no hay flechas.
    """

    table: Table | None
    saved: SavedFilter | None

    @property
    def table_area(self) -> Area | None:
        return self.table.area if self.table else None


@dataclass(frozen=True, slots=True)
class ColumnValues:
    """La lista de una columna, lo que ya la filtra y el formato de sus datos."""

    values: FilterValues
    rule: ColumnFilter | None
    style: CellStyle


def filter_at(content: BookContent, index: int, area: Area) -> FilterPlace:
    content.check_has_cells(index)
    tables = content.sheet(index).tables
    table = next((table for table in tables if table.area.contains(area)), None)
    return FilterPlace(table, saved_filter(content, index, table))


def saved_filter(content: BookContent, index: int, table: Table | None) -> SavedFilter | None:
    """El filtro de esa tabla o, sin ella, el de la hoja; None si no tiene flechas."""
    part = content.info.sheets[index].part
    try:
        return read_filter(content.package, part, table and table.area)
    except (PackageError, ValueError) as exc:
        name = content.info.sheets[index].name
        raise WorkbookFileError(f"No se pudo leer el filtro de {name}.") from exc


def toggle_filter(content: BookContent, index: int, area: Area) -> Change:
    """El botón Filtro: pone las flechas a la lista de lo elegido, o las quita y muestra todo."""
    place = filter_at(content, index, area)
    if place.saved is None:
        saved = SavedFilter(_new_area(content, index, area, place.table))
        return _changed(content, index, place, saved, {}, {})
    package = without_filter(content.package, content.info.sheets[index].part, place.table_area)
    return _put(content, index, package, _all_shown(place.saved.area), place.saved.area)


def filter_column(
    content: BookContent, index: int, area: Area, column: int, rule: ColumnFilter | None
) -> Change:
    """
    Filtra una columna de la lista de lo elegido, y le pone las flechas si no las tiene. None quita
    lo que filtraba. Las demás columnas siguen filtrando lo suyo.
    """
    place = filter_at(content, index, area)
    old = place.saved or SavedFilter(_new_area(content, index, area, place.table))
    filters = {**old.filters}
    filters.pop(column, None)
    if rule is not None:
        filters[column] = as_saved(rule)
    return _applied(content, index, place, SavedFilter(old.area, dict(sorted(filters.items()))))


def clear_filters(content: BookContent, index: int, area: Area) -> Change:
    """Borra lo que filtra cada columna y deja las flechas."""
    place = _existing(content, index, area)
    return _applied(content, index, place, SavedFilter(place.saved.area))


def reapply_filter(content: BookContent, index: int, area: Area) -> Change:
    """Vuelve a filtrar: escribir en la lista no lo hace solo."""
    place = _existing(content, index, area)
    return _applied(content, index, place, place.saved)


def column_values(content: BookContent, index: int, area: Area, column: int) -> ColumnValues:
    """
    Lo que muestra la flecha de esa columna: los valores de las filas que dejan pasar las otras
    columnas, sin las ocultas a mano, y también los que ella misma esconde.
    """
    place, sheet, info = _existing(content, index, area), content.sheet(index), content.info
    saved, styles = place.saved, info.styles
    if not saved.area.left <= column <= saved.area.right:
        raise EditError("Se filtra por una columna de la lista.")
    area = saved.area if place.table else grown_below(sheet, saved.area)
    rule = saved.filters.get(column)
    others = {key: other for key, other in saved.filters.items() if key != column}
    away = planned_filter(sheet, area, others, styles, uses_1904=info.uses_1904_dates).hidden
    cells = [
        (row, seen_cell(sheet, row, column, styles, info.uses_1904_dates))
        for row in _body(area)
        if row not in away
    ]
    passes = _passes(rule, [cell for _, cell in cells])
    listed = [cell for row, cell in cells if not sheet.is_row_hidden(row) or not passes(cell)]
    # Las condiciones se vuelven a escribir como los datos de la columna.
    first = next((row for row, cell in cells if not cell.is_blank), area.top + 1)
    return ColumnValues(filter_values(listed, rule), rule, styles[sheet.style_at(first, column)])


def _passes(rule: ColumnFilter | None, cells: Sequence[Seen]) -> Test:
    """Si la columna deja ver una celda; con un filtro que la suite no aplica no se sabe: no."""
    if rule is None:
        return lambda _cell: True
    if isinstance(rule, OtherFilter):
        return lambda _cell: False
    return test_of(rule, cells)[0]


def _existing(content: BookContent, index: int, area: Area) -> FilterPlace:
    place = filter_at(content, index, area)
    if place.saved is None:
        raise EditError("Aquí no hay ningún filtro puesto.")
    return place


def _new_area(content: BookContent, index: int, area: Area, table: Table | None) -> Area:
    """Dónde van las flechas nuevas. EditError si no hay una lista."""
    if table is not None:
        if not table.header_rows:
            raise EditError("La tabla no muestra su encabezado, y ahí van las flechas.")
        return replace(table.area, bottom=table.body.bottom)
    sheet = content.sheet(index)
    found, _ = list_around(sheet, area, content.info.styles)
    found = with_content(sheet, found)
    if not any(cell.value is not None for _, _, cell in sheet.cells_in(found)):
        raise EditError("Aquí no hay una lista para filtrar: elige una celda con datos.")
    if any(table.area.overlaps(found) for table in sheet.tables):
        raise EditError("Lo elegido se cruza con una tabla: elige una celda dentro de ella.")
    return found


def _applied(content: BookContent, index: int, place: FilterPlace, saved: SavedFilter) -> Change:
    """El filtro ya decidido, con las filas que esconde y las que muestra."""
    sheet, area = content.sheet(index), saved.area
    if place.table is None:
        area = grown_below(sheet, area)
    plan = planned_filter(
        sheet, area, saved.filters, content.info.styles, uses_1904=content.info.uses_1904_dates
    )
    hidden = {row: row in plan.hidden for row in _body(area)}
    # El nombre oculto lleva el área de antes de alargarse.
    return _changed(content, index, place, saved, plan.limits, hidden, area)


def _changed(
    content: BookContent,
    index: int,
    place: FilterPlace,
    saved: SavedFilter,
    limits: Mapping[int, float],
    hidden: Mapping[int, bool],
    area: Area | None = None,
) -> Change:
    package, part = content.package, content.info.sheets[index].part
    try:
        if place.saved is None:
            package = with_filter(package, part, SavedFilter(saved.area), {}, place.table_area)
        wanted = replace(saved, area=area or saved.area)
        package = with_filter(package, part, wanted, limits, place.table_area)
    except PackageError as exc:
        name = content.info.sheets[index].name
        raise WorkbookFileError(f"No se pudo filtrar en {name}: {exc}.") from exc
    return _put(content, index, package, hidden, wanted.area)


def _put(
    content: BookContent, index: int, package: Package, hidden: Mapping[int, bool], area: Area
) -> Change:
    sheet, part = content.sheet(index), content.info.sheets[index].part
    rows = {
        row: replace(sheet.row_formats.get(row, RowFormat()), hidden=is_hidden)
        for row, is_hidden in hidden.items()
        if sheet.is_row_hidden(row) != is_hidden
    }
    before, after = changed_extras(content.package, package, part)
    content.change_extras(index, package)
    change = Change(index, Snapshot({}, extras=before), Snapshot({}, extras=after), by_filter=True)
    state = LineState(tuple(sheet.column_formats), defaults_of(sheet), rows)
    return lines_change(content, index, area, state, change)


def _all_shown(area: Area) -> dict[int, bool]:
    return dict.fromkeys(_body(area), False)


def _body(area: Area) -> Iterable[int]:
    return range(area.top + 1, area.bottom + 1)
