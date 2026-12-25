"""De los campos de un CSV a las celdas de una hoja, y de una hoja a sus filas de campos."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from domain.delimited.records import Record
from domain.delimited.values import FieldValue, field_text, read_field
from domain.sheets.cell_text import format_code
from domain.sheets.cells import Sheet
from domain.sheets.editing import MAX_TEXT, EditError
from domain.sheets.references import MAX_COLUMN, MAX_ROW
from domain.sheets.sheet_names import check_sheet_name
from domain.sheets.styles import CellStyle

_NOT_IN_NAMES = ":\\/?*[]"


class TooBigError(Exception):
    """No cabe en una hoja. El mensaje se muestra: Excel lo recorta y aquí no se pierde nada."""


def sheet_name_for(text: str) -> str:
    """Como en Excel, la hoja se llama igual que el archivo. Vacío si no queda nombre posible."""
    name = "".join(sign for sign in text if sign not in _NOT_IN_NAMES and sign.isprintable())
    while name := name.strip("' "):
        try:
            check_sheet_name(name, ())
            break
        except EditError:
            name = name[:-1]
    return name


def cells_of(records: Sequence[Record], decimal: str) -> Iterator[tuple[int, int, FieldValue]]:
    """Fila, columna y valor de cada campo que no está vacío."""
    if len(records) > MAX_ROW:
        raise TooBigError(f"tiene más de {MAX_ROW} filas, las que caben en una hoja")
    for row, record in enumerate(records, start=1):
        if len(record.fields) > MAX_COLUMN:
            raise TooBigError(f"la fila {row} tiene más de {MAX_COLUMN} columnas")
        for column, text in enumerate(record.fields, start=1):
            if len(text) > MAX_TEXT:
                raise TooBigError(f"un campo de la fila {row} pasa de {MAX_TEXT} caracteres")
            if text:
                yield row, column, read_field(text, decimal)


def rows_of(
    sheet: Sheet, styles: Sequence[CellStyle], decimal: str, uses_1904: bool = False
) -> list[list[str]]:
    """Las filas desde la primera de la hoja, cada una hasta su última celda con algo."""
    codes: dict[int, str] = {}
    rows: list[list[str]] = []
    for number in sorted(sheet.rows):
        filled = {spot: cell for spot, cell in sheet.rows[number].items() if cell.value is not None}
        if not filled:
            continue
        rows += [[] for _ in range(number - 1 - len(rows))]
        fields = [""] * max(filled)
        for column, cell in filled.items():
            code = codes.get(cell.style)
            if code is None:
                code = codes[cell.style] = format_code(styles[cell.style])
            fields[column - 1] = field_text(cell.value, code, decimal, uses_1904)
        rows.append(fields)
    return rows
