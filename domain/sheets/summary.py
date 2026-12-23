"""
Lo que dice la barra de estado de un rango elegido.

Medido en tests/fixtures/excel_status.json: las filas ocultas no cuentan y las columnas ocultas
sí. Un error a la vista deja solo el recuento. Con un solo valor en el rango no dice nada.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from domain.formats.format_code import FormatCode, FormatError, Kind, parse_format
from domain.formats.formatting import plain_text_of
from domain.sheets.cell_text import DAYS_TO_1904, parsed_format
from domain.sheets.cells import CellError, Sheet
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle

_ZERO = "0"
_TIME = "[h]:mm:ss"
# Las 15 cifras con que cuenta Excel: 0,1 + 0,2 - 0,3 le da 0.
_PRECISION = 1e-15


@dataclass(frozen=True, slots=True)
class Summary:
    """count son las celdas a la vista con algo. None es lo que la barra no dice."""

    count: int | None = None
    total: float | None = None
    average: float | None = None


def summarize(sheet: Sheet, area: Area) -> Summary:
    count, filled, numbers = 0, 0, []
    has_error = has_numbers = False
    hidden: dict[int, bool] = {}
    for row, _, cell in sheet.cells_in(area):
        value = cell.value
        if value is None and cell.formula is None:
            continue
        filled += 1
        # Un lógico cuenta, pero no se suma.
        is_number = isinstance(value, float)
        has_numbers = has_numbers or is_number
        if row not in hidden:
            hidden[row] = sheet.is_row_hidden(row)
        if hidden[row]:
            continue
        count += 1
        if is_number:
            numbers.append(value)
        has_error = has_error or isinstance(value, CellError)
    if filled <= 1:
        return Summary()
    if has_error or not has_numbers:
        return Summary(count)
    # Con todos los números ocultos, Excel dice que suman 0 y no da el promedio.
    total = math.fsum(numbers)
    if abs(total) < _PRECISION * math.fsum(map(abs, numbers)):
        total = 0.0
    return Summary(count, total, total / len(numbers) if numbers else None)


def summary_text(value: float | None, style: CellStyle, uses_1904: bool = False) -> str | None:
    """
    El total o el promedio con el formato de la celda activa; None si con él no se puede mostrar,
    como una fecha negativa.
    """
    if value is None:
        return None
    if value == 0:
        return _ZERO
    parsed = _with_whole_hours(parsed_format(style))
    has_dates = any(section.is_date for section in parsed.numbers)
    try:
        return plain_text_of(value + DAYS_TO_1904 * (uses_1904 and has_dates), parsed)
    except FormatError:
        return None


def _with_whole_hours(parsed: FormatCode) -> FormatCode:
    """Un formato que solo tiene hora pasa a horas sin tope, con minutos, segundos y decimales."""
    first = parsed.numbers[0] if parsed.numbers else None
    if first is None or not first.is_date:
        return parsed
    if any(token.kind is Kind.DATE and token.text[0] not in "hs" for token in first.tokens):
        return parsed
    decimals = next((token.text for token in first.tokens if token.kind is Kind.DECIMAL), "")
    return parse_format(f"{_TIME},{decimals}" if decimals else _TIME)
