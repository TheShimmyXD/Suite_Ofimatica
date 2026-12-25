"""
Qué filas deja a la vista un filtro, como Excel. Medido en excel_sorting.json (filters).

"Igual a" compara con el texto que se ve; lo demás compara el valor, y un texto nunca se cruza con
un número. Los espacios a los lados y las mayúsculas no cuentan; las tildes, sí.
"""

from __future__ import annotations

import math
import operator
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from enum import Enum

from domain.conditional.rules import rounded
from domain.formats.format_code import FormatError
from domain.formats.formatting import write_value
from domain.formulas.calendar import LAST_DAY, from_serial
from domain.formulas.spanish import DIGITS, ERROR_TEXTS
from domain.sheets.cell_text import DAYS_TO_1904, cell_text, format_code, parsed_format
from domain.sheets.cells import CellError, Sheet, Value
from domain.sheets.editing import EditError
from domain.sheets.entry import entry_text, read_entry
from domain.sheets.references import MAX_ROW, Area
from domain.sheets.series import Moment, moment_of
from domain.sheets.styles import CellStyle
from domain.sheets.text_match import has_wildcards, wildcards, without_marks
from domain.sheets.text_order import text_order

# Ancho de sobra para que un número se vea entero.
_ROOMY = 10_000
# Una fecha negativa, sea cual sea el ancho.
_NOT_SHOWN = "#######"
_DAY_S, _HOUR_S, _MINUTE_S = 24 * 60 * 60, 60 * 60, 60
_RX_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:E[+-]?\d+)?", re.ASCII | re.IGNORECASE)
_LOGICAL = {"TRUE": True, "FALSE": False}


class Comparison(Enum):
    """Cómo se compara, con el nombre que le da el archivo."""

    EQUAL = "equal"
    NOT_EQUAL = "notEqual"
    GREATER = "greaterThan"
    GREATER_OR_EQUAL = "greaterThanOrEqual"
    LESS = "lessThan"
    LESS_OR_EQUAL = "lessThanOrEqual"


_ORDERS: dict[Comparison, Callable[[object, object], bool]] = {
    Comparison.GREATER: operator.gt,
    Comparison.GREATER_OR_EQUAL: operator.ge,
    Comparison.LESS: operator.lt,
    Comparison.LESS_OR_EQUAL: operator.le,
}


@dataclass(frozen=True, slots=True)
class Condition:
    """
    text va como en el archivo: con EQUAL es lo que se ve (VERDADERO, 1,5), y con las demás, el
    valor (TRUE, 1.5). Vacío es "sin nada".
    """

    comparison: Comparison
    text: str


@dataclass(frozen=True, slots=True)
class Conditions:
    """Una o dos condiciones; needs_all es que se cumplan las dos."""

    tests: tuple[Condition, ...]
    needs_all: bool = False


@dataclass(frozen=True, slots=True)
class ChosenValues:
    """
    Lo marcado en la lista: textos como se ven, si van las vacías, y fechas por año, mes, día,
    hora, minuto y segundo, hasta donde se diga: (2026, 1) es todo enero.
    """

    texts: tuple[str, ...] = ()
    has_blanks: bool = False
    dates: tuple[tuple[int, ...], ...] = ()


@dataclass(frozen=True, slots=True)
class TopItems:
    """Los más altos, o los más bajos: tantos, o ese tanto por ciento."""

    count: float
    is_top: bool = True
    is_percent: bool = False


@dataclass(frozen=True, slots=True)
class AverageSide:
    """Los que pasan del promedio, o los que no llegan."""

    is_above: bool


@dataclass(frozen=True, slots=True)
class MonthsOfYear:
    """Las fechas entre esos dos meses, de cualquier año."""

    first: int
    last: int


@dataclass(frozen=True, slots=True)
class OtherFilter:
    """Uno que la suite conserva y no sabe aplicar, con el nombre que le da el archivo."""

    name: str


type ColumnFilter = ChosenValues | Conditions | TopItems | AverageSide | MonthsOfYear | OtherFilter


@dataclass(frozen=True, slots=True)
class FilterPlan:
    """
    Cómo queda la lista. area lleva el encabezado; hidden son sus filas que se esconden, y las
    demás se muestran. limits es, por columna, el número que Excel anota junto a los primeros y al
    promedio.
    """

    area: Area
    hidden: frozenset[int]
    limits: Mapping[int, float] = field(default_factory=dict)


def planned_filter(
    sheet: Sheet,
    area: Area,
    filters: Mapping[int, ColumnFilter],
    styles: Sequence[CellStyle],
    *,
    uses_1904: bool = False,
) -> FilterPlan:
    """
    Filtra el área, con su encabezado, por esas columnas de la hoja: una fila se ve si cumple en
    todas. EditError si Excel tampoco lo deja, o si hay un filtro que la suite no sabe aplicar.
    """
    rows = range(area.top + 1, area.bottom + 1)
    shown, limits = set(rows), {}
    for column, rule in filters.items():
        if not area.left <= column <= area.right:
            raise EditError("Se filtra por una columna de la lista.")
        cells = {row: seen_cell(sheet, row, column, styles, uses_1904) for row in rows}
        test, limit = test_of(rule, list(cells.values()))
        shown &= {row for row, cell in cells.items() if test(cell)}
        if limit is not None:
            limits[column] = limit
    return FilterPlan(area, frozenset(rows) - shown, limits)


def typed_condition(
    comparison: Comparison, text: str, today: date, *, uses_1904: bool = False
) -> Condition:
    """Una condición como la escribe el autor, con fechas y coma decimal, pasada a la del archivo."""
    if comparison is Comparison.EQUAL or has_wildcards(text) or text.startswith("="):
        return Condition(comparison, text)
    value = read_entry(text, CellStyle(), today, uses_1904).content
    if isinstance(value, bool):
        return Condition(comparison, str(value).upper())
    if isinstance(value, CellError):
        return Condition(comparison, value.code)
    if isinstance(value, float):
        return Condition(comparison, f"{value:.{DIGITS}g}")
    # Sin nada va un espacio, como lo escribe Excel.
    return Condition(comparison, text or " ")


def written_condition(rule: Condition, style: CellStyle, *, uses_1904: bool = False) -> str:
    """Lo contrario de typed_condition: el valor de una condición como se escribe en ese formato."""
    if rule.comparison is Comparison.EQUAL or has_wildcards(rule.text):
        return rule.text
    value = _typed(rule.text)
    return value if isinstance(value, str) else entry_text(value, style, uses_1904)


def as_saved(rule: ColumnFilter) -> ColumnFilter:
    """La misma regla como la guarda Excel: "igual a" sin comodines es una lista de valores."""
    if not isinstance(rule, Conditions) or (rule.needs_all and len(rule.tests) > 1):
        return rule
    texts = [test.text for test in rule.tests if test.comparison is Comparison.EQUAL]
    if len(texts) < len(rule.tests) or any(map(has_wildcards, texts)):
        return rule
    chosen = tuple(without_marks(text.strip()) for text in texts if text.strip())
    return ChosenValues(chosen, has_blanks=len(chosen) < len(texts))


def grown_below(sheet: Sheet, area: Area) -> Area:
    """El área con lo que se haya escrito justo debajo: Excel la alarga cada vez que filtra."""
    while area.bottom < MAX_ROW:
        below = replace(area, top=area.bottom + 1, bottom=area.bottom + 1)
        if all(c.value is None and c.formula is None for _, _, c in sheet.cells_in(below)):
            break
        area = replace(area, bottom=below.bottom)
    return area


# -- Una celda y una regla -----------------------------------------------


@dataclass(frozen=True, slots=True)
class Seen:
    """
    Una celda: su valor, el texto que se ve, como se compara (text) y como se muestra (shown), y
    sus partes si es una fecha.
    """

    value: Value
    text: str
    date: tuple[int, ...] | None = None
    shown: str = ""

    @property
    def is_blank(self) -> bool:
        """También una fórmula que da "" o solo espacios, y un número que su formato no muestra."""
        return not self.text

    @property
    def number(self) -> float | None:
        value = self.value
        is_number = isinstance(value, int | float) and not isinstance(value, bool)
        return value if is_number else None


type Test = Callable[[Seen], bool]


def seen_cell(
    sheet: Sheet, row: int, column: int, styles: Sequence[CellStyle], uses_1904: bool
) -> Seen:
    cell = sheet.cell(row, column)
    if cell is None or cell.value is None:
        return Seen(None, "")
    style = styles[cell.style]
    text = cell_text(cell.value, style, _ROOMY, uses_1904).text.strip()
    if text and not text.strip("#"):
        text = _NOT_SHOWN
    return Seen(cell.value, _plain(text), _date_of(cell.value, style, uses_1904), text)


def _plain(text: str) -> str:
    return text.strip().casefold()


def _date_of(value: Value, style: CellStyle, uses_1904: bool) -> tuple[int, ...] | None:
    if isinstance(value, bool | str | CellError):
        return None
    try:
        _, section = write_value(value, parsed_format(style))
    except FormatError:
        return None
    if moment_of(section, format_code(style)) in (None, Moment.HOUR):
        return None
    seconds = math.floor((value + DAYS_TO_1904 * uses_1904) * _DAY_S + 0.5)
    day, left = divmod(seconds, _DAY_S)
    if not 0 <= day <= LAST_DAY:
        return None
    hour, left = divmod(left, _HOUR_S)
    return *from_serial(day), hour, *divmod(left, _MINUTE_S)


def test_of(rule: ColumnFilter, cells: Sequence[Seen]) -> tuple[Test, float | None]:
    """Lo que debe cumplir una celda, y el límite que sale de las de su columna, si lo hay."""
    match rule:
        case ChosenValues():
            return _chosen(rule), None
        case Conditions(tests, needs_all):
            found, join = [_condition(test) for test in tests], all if needs_all else any
            return lambda cell: join(test(cell) for test in found), None
        case TopItems():
            limit = _top_limit(rule, _numbers(cells))
            return _beyond(operator.ge if rule.is_top else operator.le, limit), limit
        case AverageSide(is_above):
            numbers = _numbers(cells)
            limit = math.fsum(numbers) / len(numbers)
            return _beyond(operator.gt if is_above else operator.lt, limit), limit
        case MonthsOfYear(first, last):
            return lambda cell: cell.date is not None and first <= cell.date[1] <= last, None
    raise EditError(
        "Esta lista tiene un filtro por color, por icono o por fecha de hoy, que la suite todavía "
        "no sabe aplicar. Quítalo para poder filtrar."
    )


def _chosen(rule: ChosenValues) -> Test:
    texts = {_plain(text) for text in rule.texts}

    def test(cell: Seen) -> bool:
        if cell.is_blank:
            return rule.has_blanks
        if rule.dates and cell.date is not None:
            # Con fechas en la lista, los textos no deciden sobre las celdas de fecha.
            return any(cell.date[: len(parts)] == parts for parts in rule.dates)
        return cell.text in texts

    return test


def _condition(rule: Condition) -> Test:
    if rule.comparison in _ORDERS:
        return _ordered(_ORDERS[rule.comparison], _typed(rule.text))
    equals = _equals(rule)
    if rule.comparison is Comparison.NOT_EQUAL:
        return lambda cell: not equals(cell)
    return equals


def _equals(rule: Condition) -> Test:
    wanted = _plain(rule.text)
    if not wanted:
        return lambda cell: cell.is_blank
    if has_wildcards(wanted):
        # Un comodín solo encuentra textos: * no es "cualquier cosa".
        pattern = wildcards(wanted)
        return lambda cell: isinstance(cell.value, str) and bool(pattern.fullmatch(cell.text))
    if rule.comparison is Comparison.EQUAL:
        text = without_marks(wanted)
        return lambda cell: cell.text == text
    key = _key(_typed(without_marks(rule.text)))
    return lambda cell: _key(cell.value) == key


def _ordered(compare: Callable[[object, object], bool], limit: Value) -> Test:
    kind, wanted = _key(limit)

    def test(cell: Seen) -> bool:
        found, value = _key(cell.value)
        if found != kind or kind == "error":
            return False
        if kind == "text":
            return compare(text_order(value), text_order(wanted))
        return compare(value, wanted)

    return test


def _key(value: Value) -> tuple[str, object]:
    """Con qué se compara un valor. Dos de distinto tipo nunca son iguales."""
    if value is None:
        return "blank", None
    if isinstance(value, bool):
        return "logical", value
    if isinstance(value, CellError):
        return "error", value.code
    if isinstance(value, str):
        return "text", _plain(value)
    return "number", rounded(value)


def _typed(text: str) -> Value:
    """El valor que nombra una condición del archivo, siempre con punto decimal y en inglés."""
    clean = text.strip()
    if clean.upper() in _LOGICAL:
        return _LOGICAL[clean.upper()]
    if clean.upper() in ERROR_TEXTS:
        return CellError(clean.upper())
    return float(clean) if _RX_NUMBER.fullmatch(clean) else clean


def _numbers(cells: Sequence[Seen]) -> list[float]:
    """Los de la columna. Excel no filtra por ellos si no hay ninguno, o si hay un error."""
    if any(isinstance(cell.value, CellError) for cell in cells):
        raise EditError(
            "La columna tiene errores: no se pueden buscar sus primeros ni su promedio."
        )
    numbers = [cell.number for cell in cells if cell.number is not None]
    if not numbers:
        raise EditError("La columna no tiene números.")
    return numbers


def _top_limit(rule: TopItems, numbers: list[float]) -> float:
    count = math.floor(len(numbers) * rule.count / 100) if rule.is_percent else int(rule.count)
    ordered = sorted(numbers, reverse=rule.is_top)
    return ordered[min(max(count, 1), len(ordered)) - 1]


def _beyond(compare: Callable[[object, object], bool], limit: float) -> Test:
    return lambda cell: cell.number is not None and compare(cell.number, limit)
