"""Ordenar y filtrar listas en el escritorio."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date

from app.cell_views import cell_views
from app.desk import WorkbookDesk
from app.desk_views import Edited
from app.sorting import SortOrder
from app.workbooks import OpenWorkbook
from domain.sheets.cells import Sheet
from domain.sheets.filter_values import ColumnKind, FilterValues, kind_of, sorting_kind
from domain.sheets.filtering import (
    AverageSide,
    ChosenValues,
    ColumnFilter,
    Comparison,
    Conditions,
    TopItems,
    seen_cell,
    typed_condition,
    written_condition,
)
from domain.sheets.history import Change
from domain.sheets.protection import Permission
from domain.sheets.references import Area
from domain.sheets.sorting import SortKey, list_around, wider_list
from domain.sheets.styles import CellStyle


@dataclass(frozen=True, slots=True)
class ListView:
    """
    La lista que se va a ordenar, con su encabezado si has_heading. headings es lo que se ve en
    cada celda de su primera fila, sea o no el encabezado, y kinds, de qué es cada columna.
    """

    area: Area
    has_heading: bool
    headings: list[str]
    kinds: list[ColumnKind]


@dataclass(frozen=True, slots=True)
class ConditionView:
    """Una condición como la escribiría el autor en esa columna."""

    comparison: Comparison
    text: str


@dataclass(frozen=True, slots=True)
class RuleView:
    """
    Lo que ya filtra una columna, si no es una lista de valores: lo que el cuadro muestra al
    abrirse. Solo viene uno; other es un filtro que la suite conserva y no sabe cambiar.
    """

    conditions: list[ConditionView] = field(default_factory=list)
    needs_all: bool = False
    top: TopItems | None = None
    above_average: bool | None = None
    other: bool = False


@dataclass(frozen=True, slots=True)
class ColumnView:
    """Lo que muestra la flecha de una columna. rule es None si filtra por valores o no filtra."""

    values: FilterValues
    is_filtering: bool
    rule: RuleView | None


@dataclass(frozen=True, slots=True)
class Sorted:
    """
    Lo que hizo un botón de ordenar: el cambio o, si lo elegido es una sola columna de una lista
    más ancha, esa lista, para preguntar si se ordena entera.
    """

    edited: Edited | None = None
    wider: Area | None = None


class ListDesk:
    """Las listas del libro que tiene abierto el escritorio, sea cual sea."""

    def __init__(self, desk: WorkbookDesk) -> None:
        self._desk = desk

    def list_at(self, index: int, area: Area) -> ListView:
        """Lo que el cuadro de ordenar muestra al abrirse, para lo elegido."""

        def look(book: OpenWorkbook) -> ListView:
            self._desk.protection.check_allowed(book, index, Permission.SORT)
            sheet = book.sheet(index)
            table = next((table for table in sheet.tables if table.area.contains(area)), None)
            if table is None:
                found, has_heading = list_around(sheet, area, book.info.styles)
            else:
                found = replace(table.area, bottom=table.body.bottom)
                has_heading = bool(table.header_rows)
            first = replace(found, bottom=found.top)
            texts = {view.column: view.text for view in cell_views(book, sheet, first, {})}
            columns = range(found.left, found.right + 1)
            rows = range(found.top + has_heading, found.bottom + 1)
            kind = _kind_reader(book, sheet)
            kinds = [sorting_kind([kind(row, column) for row in rows]) for column in columns]
            headings = [texts.get(column, "") for column in columns]
            return ListView(found, has_heading, headings, kinds)

        return self._desk.read(index, look)

    def sort(
        self, index: int, area: Area, keys: list[SortKey], *, has_heading: bool, exact: bool = False
    ) -> Edited:
        """Ordena esa lista por varias columnas; la primera manda."""
        order = SortOrder(area, keys, has_heading, exact)
        return self._change(index, Permission.SORT, lambda book: book.sort_rows(index, order))

    def sort_by_cell(
        self,
        index: int,
        area: Area,
        active: tuple[int, int],
        *,
        descends: bool,
        widens: bool | None = None,
    ) -> Sorted:
        """
        Los botones de ordenar: la lista de lo elegido, por la columna de la celda activa. widens
        es la respuesta a si se ordena la lista entera; None, que aún no se ha preguntado.
        """

        def look(book: OpenWorkbook) -> Area | None:
            self._desk.protection.check_allowed(book, index, Permission.SORT)
            return wider_list(book.sheet(index), area)

        wider = None if widens is False else self._desk.read(index, look)
        if wider is not None and widens is None:
            return Sorted(wider=wider)
        edited = self._change(
            index,
            Permission.SORT,
            lambda book: book.sort_by_cell(index, wider or area, active, descends=descends),
        )
        return Sorted(edited=edited if edited.area is None else replace(edited, area=area))

    def column_values(self, index: int, area: Area, column: int) -> ColumnView:
        """Lo que muestra la flecha de esa columna: sus valores y lo que ya la filtra."""

        def look(book: OpenWorkbook) -> ColumnView:
            self._desk.protection.check_allowed(book, index, Permission.FILTER)
            found = book.column_values(index, area, column)
            rule = _rule_view(found.rule, found.style, book.info.uses_1904_dates)
            return ColumnView(found.values, found.rule is not None, rule)

        return self._desk.read(index, look)

    def toggle_filter(self, index: int, area: Area) -> Edited:
        def order(book: OpenWorkbook) -> Change:
            self._desk.protection.check_open(book, index, "poner ni quitar las flechas de filtro")
            return book.toggle_filter(index, area)

        return self._desk.change(index, order)

    def filter_column(
        self, index: int, area: Area, column: int, rule: ColumnFilter | None
    ) -> Edited:
        """
        Filtra una columna de la lista donde está el área; None le quita lo que filtraba. Las
        condiciones van como las escribe el autor.
        """

        def order(book: OpenWorkbook) -> Change:
            wanted = rule
            if isinstance(rule, Conditions):
                uses_1904 = book.info.uses_1904_dates
                tests = tuple(
                    typed_condition(test.comparison, test.text, date.today(), uses_1904=uses_1904)
                    for test in rule.tests
                )
                wanted = replace(rule, tests=tests)
            return book.filter_column(index, area, column, wanted)

        return self._change(index, Permission.FILTER, order)

    def clear_filters(self, index: int, area: Area) -> Edited:
        return self._change(index, Permission.FILTER, lambda book: book.clear_filters(index, area))

    def reapply_filter(self, index: int, area: Area) -> Edited:
        return self._change(index, Permission.FILTER, lambda book: book.reapply_filter(index, area))

    def _change(
        self, index: int, permission: Permission, order: Callable[[OpenWorkbook], Change]
    ) -> Edited:
        def allowed(book: OpenWorkbook) -> Change:
            self._desk.protection.check_allowed(book, index, permission)
            return order(book)

        return self._desk.change(index, allowed)


def _kind_reader(book: OpenWorkbook, sheet: Sheet) -> Callable[[int, int], ColumnKind | None]:
    """De qué es cada celda. Dar formato a todas tardaría: basta una por estilo, tipo y signo."""
    known: dict[tuple, ColumnKind | None] = {}

    def read(row: int, column: int) -> ColumnKind | None:
        cell = sheet.cell(row, column)
        value = None if cell is None else cell.value
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        sign = (value > 0) - (value < 0) if isinstance(value, int | float) else 0
        key = (cell.style, type(value), sign)
        if key not in known:
            styles, uses_1904 = book.info.styles, book.info.uses_1904_dates
            known[key] = kind_of(seen_cell(sheet, row, column, styles, uses_1904))
        return known[key]

    return read


def _rule_view(rule: ColumnFilter | None, style: CellStyle, uses_1904: bool) -> RuleView | None:
    match rule:
        case None | ChosenValues():
            return None
        case Conditions(tests, needs_all):
            shown = [
                ConditionView(test.comparison, written_condition(test, style, uses_1904=uses_1904))
                for test in tests
            ]
            return RuleView(shown, needs_all)
        case TopItems():
            return RuleView(top=rule)
        case AverageSide(is_above):
            return RuleView(above_average=is_above)
    return RuleView(other=True)
