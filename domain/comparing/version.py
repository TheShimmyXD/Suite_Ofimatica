"""Las hojas de una versión, preparadas para compararlas con las de la otra."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property

from domain.comparing.aligning import Line
from domain.comparing.formula_references import formula_parts
from domain.sheets.cells import Cell, FormulaKind, Sheet, Value
from domain.sheets.editing import group_firsts, own_formula
from domain.sheets.styles import CellStyle
from domain.sheets.workbook import SheetInfo

Spot = tuple[int, int]
# Excel calcula y muestra con 15 cifras: lo que difiere después no es un cambio.
_DIGITS = 15


@dataclass(frozen=True, slots=True)
class Version:
    """Una versión del libro, con todas sus hojas leídas."""

    infos: Sequence[SheetInfo]
    sheets: Sequence[Sheet]
    styles: Sequence[CellStyle]


class Numbers:
    """Le da un número a cada cosa distinta, el mismo en las dos versiones."""

    def __init__(self) -> None:
        self._known: dict[Hashable, int] = {}

    def of(self, item: Hashable) -> int:
        return self._known.setdefault(item, len(self._known))


def value_key(value: Value) -> Hashable:
    """Lo que hace que dos valores sean el mismo: 1, "1" y VERDADERO no lo son."""
    if isinstance(value, float):
        return float, float(f"{value:.{_DIGITS}g}")
    return type(value), value


def style_key(style: CellStyle) -> Hashable:
    """Lo que hace que dos formatos sean el mismo aunque el libro los numere distinto."""
    if style.number_format_is_builtin:
        return style
    return replace(style, number_format_id=-1)


def style_numbers(styles: Iterable[CellStyle], numbers: Numbers) -> list[int]:
    return [numbers.of(style_key(style)) for style in styles]


@dataclass
class SheetLines:
    """
    Una hoja con lo que se necesita para emparejar sus líneas. looks da, por cada estilo del
    libro, su número común a las dos versiones.
    """

    sheet: Sheet
    looks: Sequence[int]
    numbers: Numbers
    # Las fórmulas con su propio texto.
    formulas: dict[Spot, tuple[FormulaKind, str]] = field(init=False, default_factory=dict)
    # Las celdas donde escribe una matriz: su valor es un resultado.
    spilled: set[Spot] = field(init=False, default_factory=set)
    # Lo escrito en cada celda, sin contar a qué celdas apunta una fórmula.
    items: dict[Spot, int] = field(init=False, default_factory=dict)

    def __post_init__(self) -> None:
        firsts = group_firsts(self.sheet)
        filled = [
            ((row, column), cell)
            for row, cells in self.sheet.rows.items()
            for column, cell in cells.items()
            if cell.formula is not None or cell.value is not None
        ]
        for spot, cell in filled:
            if cell.formula is not None:
                self._add_formula(spot, cell, firsts)
        for spot, cell in filled:
            self.items[spot] = self.numbers.of(self._item(spot, cell))

    def _add_formula(self, spot: Spot, cell: Cell, firsts: dict[int | None, Spot]) -> None:
        own = own_formula(self.sheet, *spot, firsts)
        self.formulas[spot] = (own.kind, own.text) if own else (FormulaKind.NORMAL, "")
        area = cell.formula.area
        if area is not None and cell.formula.kind in (FormulaKind.ARRAY, FormulaKind.DATA_TABLE):
            self.spilled.update((row, column) for row, column, _ in self.sheet.cells_in(area))
            self.spilled.discard(spot)

    def _item(self, spot: Spot, cell: Cell) -> Hashable:
        if spot in self.formulas:
            kind, text = self.formulas[spot]
            return kind, formula_parts(text).frame
        return "matriz" if spot in self.spilled else value_key(cell.value)

    @cached_property
    def height(self) -> int:
        """La última fila con algo escrito."""
        return max((row for row, _ in self.items), default=0)

    @cached_property
    def width(self) -> int:
        return max((column for _, column in self.items), default=0)

    def loose_columns(self) -> list[Line]:
        """Cada columna con lo que tiene escrito y cuántas veces, sin contar en qué filas."""
        found: list[Counter[int]] = [Counter() for _ in range(self.width)]
        for (_, column), item in self.items.items():
            found[column - 1][item] += 1
        return [
            frozenset((item, time) for item, count in items.items() for time in range(count))
            for items in found
        ]

    def lines(self, crossing: Callable[[int], int | None], *, by_columns: bool) -> list[Line]:
        """
        Cada fila (o columna) con lo que tiene en las columnas (o filas) que están en las dos
        versiones. crossing dice su lugar en la nueva, o None si solo están en una.
        """
        found: list[list[tuple[int, int]]]
        found = [[] for _ in range(self.width if by_columns else self.height)]
        for (row, column), item in self.items.items():
            line, across = (column, row) if by_columns else (row, column)
            place = crossing(across)
            if place is not None:
                found[line - 1].append((place, item))
        return [frozenset(items) for items in found]

    def look(self, row: int, column: int) -> int:
        return self.looks[self.sheet.style_at(row, column)]

    def band_look(self, row: int, column: int) -> int:
        """El que la fila o la columna le dan a una celda sin estilo propio."""
        return self.looks[self.sheet.band_style(row, column)]
