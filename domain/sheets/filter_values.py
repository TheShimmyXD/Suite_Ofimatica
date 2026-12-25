"""
La lista de valores que muestra la flecha de un filtro. Medida en excel_filter_lists.json.

Van primero las fechas, de los años más nuevos a los más viejos; después números, textos, FALSO,
VERDADERO, errores y, al final, las vacías. Lo que se ve igual va una sola vez, y la primera celda
que lo tiene decide su sitio y su letra.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum

from domain.sheets.cells import CellError
from domain.sheets.filtering import (
    ChosenValues,
    ColumnFilter,
    Comparison,
    Condition,
    Conditions,
    Seen,
    Test,
    test_of,
)
from domain.sheets.text_order import text_order

# Las que admite la lista de Excel, según sus límites publicados.
MAX_ITEMS = 10_000
_DAY_PARTS = 3
_ERRORS = ("#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A")


class ColumnKind(Enum):
    """De qué es una columna. Con las mismas celdas de dos clases, manda la que va antes."""

    TEXT = "text"
    NUMBER = "number"
    DATE = "date"


@dataclass(frozen=True, slots=True)
class ValueItem:
    """Un renglón con lo que se ve en sus celdas."""

    text: str
    is_marked: bool


@dataclass(frozen=True, slots=True)
class DateItem:
    """Una fecha: año, mes y día y, si alguna de la columna tiene hora, hasta el segundo."""

    parts: tuple[int, ...]
    is_marked: bool


@dataclass(frozen=True, slots=True)
class FilterValues:
    """
    blanks es si están marcadas las vacías; None si no hay. is_cut es que no caben todos. kind
    decide qué órdenes y qué condiciones ofrece el menú.
    """

    dates: list[DateItem]
    texts: list[ValueItem]
    blanks: bool | None
    is_cut: bool = False
    kind: ColumnKind = ColumnKind.TEXT


def filter_values(cells: Sequence[Seen], rule: ColumnFilter | None) -> FilterValues:
    """La lista de esas celdas, con las marcas que le tocan por lo que ya filtra la columna."""
    is_marked = _marks(rule)
    dates: dict[tuple[int, ...], bool] = {}
    texts: dict[str, Seen] = {}
    blanks: bool | None = None
    # Una lista larga repite: cada valor se mira una vez.
    for cell in dict.fromkeys(cells):
        if cell.is_blank:
            blanks = is_marked(cell)
        elif cell.date is not None:
            dates[cell.date] = dates.get(cell.date, False) or is_marked(cell)
        else:
            texts.setdefault(cell.text, cell)
    days, found = _dates(dates)[:MAX_ITEMS], sorted(texts.values(), key=_place)
    items = [ValueItem(cell.shown, is_marked(cell)) for cell in found[: MAX_ITEMS - len(days)]]
    is_cut = len(dates) + len(texts) > MAX_ITEMS
    return FilterValues(days, items, blanks, is_cut, column_kind(cells))


def column_kind(cells: Iterable[Seen]) -> ColumnKind:
    """De lo que son más celdas. Los errores y las vacías no cuentan."""
    counts = Counter(kind_of(cell) for cell in cells)
    return max(ColumnKind, key=lambda kind: counts[kind])


def sorting_kind(kinds: Sequence[ColumnKind | None]) -> ColumnKind:
    """
    De qué es una columna para el cuadro de ordenar, por lo que es cada celda (kind_of). En un
    empate manda la clase de la última.
    """
    counts = Counter(kind for kind in reversed(kinds) if kind is not None)
    # Con las mismas, most_common da la que apareció antes.
    return counts.most_common(1)[0][0] if counts else ColumnKind.TEXT


def kind_of(cell: Seen) -> ColumnKind | None:
    """De qué es una celda; None si no cuenta."""
    if cell.is_blank or isinstance(cell.value, CellError):
        return None
    if cell.date is not None:
        return ColumnKind.DATE
    return ColumnKind.TEXT if isinstance(cell.value, str) else ColumnKind.NUMBER


def _marks(rule: ColumnFilter | None) -> Test:
    if rule is None:
        return lambda _cell: True
    if isinstance(rule, ChosenValues):
        return test_of(rule, ())[0]
    if isinstance(rule, Conditions) and _is_not_blank(rule.tests):
        return lambda cell: not cell.is_blank
    # Lo que no es una lista de valores no marca ninguno.
    return lambda _cell: False


def _is_not_blank(tests: Iterable[Condition]) -> bool:
    return all(test.comparison is Comparison.NOT_EQUAL and not test.text.strip() for test in tests)


def _dates(found: dict[tuple[int, ...], bool]) -> list[DateItem]:
    depth = None if any(any(parts[_DAY_PARTS:]) for parts in found) else _DAY_PARTS
    ordered = sorted(found.items(), key=lambda pair: (-pair[0][0], pair[0]))
    return [DateItem(parts[:depth], marked) for parts, marked in ordered]


def _place(cell: Seen) -> tuple:
    value = cell.value
    if isinstance(value, bool):
        return 2, value
    if isinstance(value, CellError):
        known = value.code in _ERRORS
        return 3, _ERRORS.index(value.code) if known else len(_ERRORS), value.code
    if isinstance(value, str):
        return 1, text_order(cell.shown)
    return 0, value, text_order(cell.shown)
