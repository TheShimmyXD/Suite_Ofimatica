"""Qué filas esconde un libro y qué hojas tienen un filtro: lo que miran SUBTOTALES y AGREGAR."""

from __future__ import annotations

import logging
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from domain.formulas.hidden_rows import FilteredSheets
from domain.formulas.moving import quoted
from domain.sheets.cells import Sheet
from domain.sheets.workbook import SheetInfo
from services.ooxml.package import Package, PackageError
from services.ooxml.structure.filter_state import read_filter
from services.ooxml.workbook_reader import read_defined_names

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RowState:
    """Dos estados iguales dan los mismos resultados. hidden va por hoja, desde 0."""

    hidden: Mapping[int, tuple[bool, frozenset[int]]]
    filtered: FilteredSheets


def read_row_state(
    package: Package, infos: Sequence[SheetInfo], sheets: Mapping[int, Sheet]
) -> RowState:
    """El filtro sale del paquete, que siempre lo trae al día; las filas, de las hojas."""
    hidden = {
        index: (sheet.rows_hidden_by_default, _hidden(sheet)) for index, sheet in sheets.items()
    }
    found = [index for index, sheet in sheets.items() if _is_filtered(package, infos[index], sheet)]
    if not found:
        return RowState(hidden, FilteredSheets())
    names = [(name.name, name.text) for name in read_defined_names(package)]
    for index, sheet in sheets.items():
        names += [(name, text) for name, text in _table_names(infos[index], sheet)]
    return RowState(hidden, FilteredSheets.of([infos[index].name for index in found], names))


def _hidden(sheet: Sheet) -> frozenset[int]:
    """Las filas que no están como las demás: ocultas o, si la hoja las esconde, a la vista."""
    usual = sheet.rows_hidden_by_default
    return frozenset(row for row, item in sheet.row_formats.items() if item.hidden != usual)


def _is_filtered(package: Package, info: SheetInfo, sheet: Sheet) -> bool:
    """Si el filtro de la hoja, o el de una de sus tablas, tiene alguna condición."""
    try:
        return any(
            (saved := read_filter(package, info.part, area)) is not None and bool(saved.filters)
            for area in (None, *(table.area for table in sheet.tables))
        )
    except (PackageError, ValueError):
        # Un filtro que no se entiende no debe impedir que el libro se calcule.
        logger.warning("No se pudo leer el filtro de una hoja: se calcula como si no tuviera")
        return False


def _table_names(info: SheetInfo, sheet: Sheet) -> Iterator[tuple[str, str]]:
    for table in sheet.tables:
        yield table.name, f"{quoted(info.name)}{table.area}"
