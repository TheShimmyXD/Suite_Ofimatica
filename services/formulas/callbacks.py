"""
Las funciones propias que el motor llama donde no hace lo mismo que Excel.

Reciben los valores ya calculados. Qué argumento pasa por cuál lo decide excel_rules.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from domain.formats.format_code import FormatError
from domain.formats.formatting import format_value
from domain.formulas.address import address_to_engine
from domain.formulas.calendar import datedif, workday
from domain.formulas.lookup import approximate_match
from domain.formulas.spanish import (
    FALSE,
    TRUE,
    criterion_to_engine,
    number_to_text,
    text_to_logical,
    text_to_number,
)
from domain.formulas.text import clean, substitute, trim

# Lo que recibe y devuelve una función propia. Un rango o una matriz llega como lista de filas.
Item = float | str | bool | dict[str, str] | None
Argument = Item | list[list[Item]]

_VALUE_ERROR: Item = {"type": "Error", "kind": "Value"}
_NUM_ERROR: Item = {"type": "Error", "kind": "Num"}
_REF_ERROR: Item = {"type": "Error", "kind": "Ref"}
_NA_ERROR: Item = {"type": "Error", "kind": "Na"}
# Desde aquí SUBSTITUTE no acepta el número de la vez.
_TOO_MANY = 2**31


def _is_error(item: Argument) -> bool:
    return isinstance(item, dict)


def _to_number(item: Item) -> Item:
    if isinstance(item, bool):
        return float(item)
    if not isinstance(item, str):
        return item
    number = text_to_number(item)
    return _VALUE_ERROR if number is None else number


def _to_text(item: Item) -> Item:
    if item is None:
        return ""
    if isinstance(item, bool):
        return TRUE if item else FALSE
    return number_to_text(item) if isinstance(item, int | float) else item


def _to_logical(item: Item) -> Item:
    if not isinstance(item, str):
        return item
    logical = text_to_logical(item)
    return _VALUE_ERROR if logical is None else logical


def _to_criterion(item: Item) -> Item:
    return criterion_to_engine(item) if isinstance(item, str) else item


def _address(text: Argument, a1_style: Argument = True) -> Argument:
    """Lo que INDIRECT busca. a1_style llega ya convertido; si es un error, manda ese error."""
    if isinstance(text, list):
        return [[_address(item, a1_style) for item in row] for row in text]
    written = _to_text(text)
    if _is_error(written) or isinstance(a1_style, list | dict):
        return written
    return address_to_engine(written, bool(a1_style))


def _each(convert: Callable[[Item], Item]) -> Callable[[Argument], Argument]:
    """La misma conversión para un valor y para cada uno de una matriz."""

    def call(argument: Argument) -> Argument:
        if isinstance(argument, list):
            return [[convert(item) for item in row] for row in argument]
        return convert(argument)

    return call


def _argument(argument: Argument) -> Argument:
    """Un valor suelto de SUM, MAX o MIN. En una matriz el motor ya se salta los textos."""
    return argument if isinstance(argument, list) else _to_number(argument)


def _condition(argument: Argument) -> Argument:
    """Un valor de AND u OR: se saltan los textos, salvo VERDADERO y FALSO sueltos."""
    if isinstance(argument, list):
        return [[None if isinstance(item, str) else item for item in row] for row in argument]
    return text_to_logical(argument) if isinstance(argument, str) else argument


def _extreme(choose: Callable[[list[float]], float]) -> Callable[..., Argument]:
    """
    MINA o MAXA. marks dice de cada argumento si es referencia (r), matriz (a) o valor (v).

    En una referencia un texto cuenta como 0 y un lógico como 0 o 1; en una matriz se saltan.
    Una matriz de un solo elemento llega como un valor suelto: por eso tiene su marca.
    """

    def call(marks: str, *arguments: Argument) -> Argument:
        numbers: list[float] = []
        for mark, argument in zip(marks, arguments, strict=True):
            if isinstance(argument, list):
                items = [item for row in argument for item in row]
                mark = "a" if mark == "v" else mark
            else:
                items = [_to_number(argument) if mark == "v" else argument]
            for item in items:
                if _is_error(item):
                    return item
                if item is None or (mark == "a" and isinstance(item, str | bool)):
                    continue
                numbers.append(0.0 if isinstance(item, str) else float(item))
        return choose(numbers) if numbers else 0.0

    return call


def _first_error(value: Argument, table: Argument, result: Argument) -> Argument:
    """VLOOKUP mira los errores en este orden: lo buscado, la tabla y al final lo demás."""
    return next((item for item in (value, table) if _is_error(item)), result)


def _counted(argument: Argument) -> Argument:
    """Un valor suelto de COUNT: un error o un texto que no es número no cuentan ni molestan."""
    if isinstance(argument, str):
        return text_to_number(argument)
    return None if _is_error(argument) else argument


def _to_index(item: Item) -> Item:
    """La fila o la columna de INDEX: una negativa es #VALUE! y no #REF!."""
    number = _to_number(item)
    return _VALUE_ERROR if isinstance(number, int | float) and number < 0 else number


def _to_match_type(item: Item) -> Item:
    """El último argumento de MATCH: vacío es 0, y cualquier error sale como #REF!."""
    return _REF_ERROR if _is_error(item) else _zero_if_empty(_to_number(item))


def _zero_if_empty(item: Item) -> Item:
    return 0.0 if item is None else item


def _to_day(item: Item) -> Item:
    """Una fecha o unos días de WORKDAY, que no acepta lógicos."""
    return _VALUE_ERROR if isinstance(item, bool) else _zero_if_empty(_to_number(item))


def _to_instance(item: Item) -> Item:
    """Cuál de las veces cambia SUBSTITUTE."""
    number = _to_day(item)
    return number if _is_error(number) or 1 <= number < _TOO_MANY else _VALUE_ERROR


def _to_formatted(item: Item) -> Item:
    """Lo que TEXT va a escribir: un texto que parece un número se escribe como número."""
    if isinstance(item, bool):
        return _to_text(item)
    number = text_to_number(item) if isinstance(item, str) else _zero_if_empty(item)
    return item if number is None else number


def _own(function: Callable[..., Item], *converters: Callable[[Item], Item]) -> Callable:
    """Una función calculada aquí: convierte sus argumentos, y si hay un error, da el primero."""

    def one(*items: Item) -> Item:
        converted = [convert(item) for convert, item in zip(converters, items, strict=False)]
        error = next(filter(_is_error, converted), None)
        return function(*converted) if error is None else error

    def call(*arguments: Argument) -> Argument:
        arrays = [argument for argument in arguments if isinstance(argument, list)]
        if not arrays:
            return one(*arguments)
        rows, columns = max(map(len, arrays)), max(len(array[0]) for array in arrays)
        return [
            [
                one(*(_at(argument, row, column) for argument in arguments))
                for column in range(columns)
            ]
            for row in range(rows)
        ]

    return call


def _at(argument: Argument, row: int, column: int) -> Item:
    """Una matriz de una sola fila o columna se repite; donde ya no llega, #N/A."""
    if not isinstance(argument, list):
        return argument
    row = 0 if len(argument) == 1 else row
    column = 0 if len(argument[0]) == 1 else column
    inside = row < len(argument) and column < len(argument[0])
    return argument[row][column] if inside else _NA_ERROR


def _datedif(start: float, end: float, unit: str) -> Item:
    result = datedif(start, end, unit)
    return _NUM_ERROR if result is None else float(result)


def _substitute(text: str, old: str, new: str, instance: float | None = None) -> str:
    return substitute(text, old, new, None if instance is None else int(instance))


def _format(value: float | str, code: str) -> Item:
    try:
        return format_value(value, code)
    except FormatError:
        return _VALUE_ERROR


def _workday(start: Argument, days: Argument, holidays: Argument = None) -> Item:
    if isinstance(start, list) or isinstance(days, list):
        return _VALUE_ERROR
    items = [i for row in holidays for i in row] if isinstance(holidays, list) else [holidays]
    first, distance = _to_day(start), _to_day(days)
    free = [_to_day(item) for item in items if item is not None]
    if error := next(filter(_is_error, [first, distance, *free]), None):
        return error
    if any(day < 0 for day in free):
        return _NUM_ERROR
    result = workday(first, distance, {math.floor(day) for day in free})
    return _NUM_ERROR if result is None else float(result)


def _match(value: Argument, table: Argument, is_reference: bool, kind: Item) -> Argument:
    """MATCH cuando no busca el valor exacto. En un valor que no es una celda no se busca."""
    if isinstance(value, list):
        return [[_match(item, table, is_reference, kind) for item in row] for row in value]
    if error := next(filter(_is_error, (value, kind, table)), None):
        return error
    if not isinstance(table, list) and not is_reference:
        return _VALUE_ERROR if isinstance(table, str) else _NA_ERROR
    rows = table if isinstance(table, list) else [[table]]
    if len(rows) > 1 and len(rows[0]) > 1:
        return _NA_ERROR
    items = [item for row in rows for item in row]
    position = approximate_match(_zero_if_empty(value), items, descending=kind < 0)
    return _NA_ERROR if position is None else float(position)


def _lookup(
    value: Argument, table: Argument, index: Argument, by_column: bool, is_reference: bool
) -> Argument:
    """
    VLOOKUP (by_column) o HLOOKUP cuando no buscan el valor exacto.

    Una celda sola llega como un valor suelto. En uno escrito en la fórmula no se busca.
    """
    if isinstance(value, list):
        return [[_lookup(i, table, index, by_column, is_reference) for i in row] for row in value]
    if isinstance(index, list):
        return [[_lookup(value, table, i, by_column, is_reference) for i in row] for row in index]
    if error := next(filter(_is_error, (value, table, index)), None):
        return error
    if not isinstance(table, list) and not is_reference:
        return _NA_ERROR
    rows = table if isinstance(table, list) else [[table]]
    lines = rows if by_column else list(zip(*rows, strict=True))
    keys = [line[0] for line in lines]
    position = approximate_match(_zero_if_empty(value), keys, descending=False)
    # Que la columna no exista solo importa si se encontró el valor.
    if position is None:
        return _NA_ERROR
    line, place = lines[position - 1], math.floor(_zero_if_empty(index))
    if place < 1:
        return _VALUE_ERROR
    return _zero_if_empty(line[place - 1]) if place <= len(line) else _REF_ERROR


# Funciones que hay que registrar en cada libro del motor.
CALLBACKS: dict[str, Callable[..., Argument]] = {
    "SUITE_NUMBER": _each(_to_number),
    "SUITE_TEXT": _each(_to_text),
    "SUITE_ADDRESS": _address,
    "SUITE_LOGICAL": _each(_to_logical),
    "SUITE_CRITERION": _each(_to_criterion),
    "SUITE_ARGUMENT": _argument,
    "SUITE_CONDITION": _condition,
    "SUITE_MINA": _extreme(min),
    "SUITE_MAXA": _extreme(max),
    "SUITE_FIRST_ERROR": _first_error,
    "SUITE_COUNTED": _counted,
    "SUITE_INDEX": _each(_to_index),
    "SUITE_MATCH_TYPE": _each(_to_match_type),
    "SUITE_MATCH": _match,
    "SUITE_LOOKUP": _lookup,
    "SUITE_TRIM": _own(trim, _to_text),
    "SUITE_CLEAN": _own(clean, _to_text),
    "SUITE_SUBSTITUTE": _own(_substitute, _to_text, _to_text, _to_text, _to_instance),
    "SUITE_FORMAT": _own(_format, _to_formatted, _to_text),
    "SUITE_DATEDIF": _own(_datedif, *[lambda item: _zero_if_empty(_to_number(item))] * 2, _to_text),
    "SUITE_WORKDAY": _workday,
}
