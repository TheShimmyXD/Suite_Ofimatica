"""Mueve una fórmula de celda: corre sus referencias relativas y deja las fijas ($)."""

from __future__ import annotations

import re

from domain.sheets.references import MAX_COLUMN, MAX_ROW, column_letters, column_number

# En orden: lo que no se toca (textos, hojas entre comillas, corchetes) va antes que las celdas.
_RX_TOKEN = re.compile(
    r"""
      (?P<keep> "(?:[^"]|"")*" | '(?:[^']|'')*' | \[(?:[^\[\]]|\[[^\[\]]*\])*\] )
    | (?P<cell> (?P<cd>\$?)(?P<c>[A-Za-z]{1,3})(?P<rd>\$?)(?P<r>[0-9]{1,7}) (?![\w.(!\\?]) )
    | (?P<columns> (?P<d1>\$?)(?P<c1>[A-Za-z]{1,3}):(?P<d2>\$?)(?P<c2>[A-Za-z]{1,3}) (?![\w.(!\\?]) )
    | (?P<rows> (?P<e1>\$?)(?P<r1>[0-9]{1,7}):(?P<e2>\$?)(?P<r2>[0-9]{1,7}) (?![\w.(!\\?]) )
    | (?P<word> [\w.\\?]+ )
    """,
    re.VERBOSE,
)


def translate(text: str, rows: int, columns: int) -> str:
    """
    La fórmula como quedaría al copiarla esas filas abajo y columnas a la derecha.

    ValueError si una referencia se sale de la hoja.
    """

    def move(match: re.Match[str]) -> str:
        found = match.groupdict()
        if found["cell"]:
            return _column(found["cd"], found["c"], columns) + _row(found["rd"], found["r"], rows)
        if found["columns"]:
            first = _column(found["d1"], found["c1"], columns)
            return f"{first}:{_column(found['d2'], found['c2'], columns)}"
        if found["rows"]:
            return f"{_row(found['e1'], found['r1'], rows)}:{_row(found['e2'], found['r2'], rows)}"
        return match.group()

    return _RX_TOKEN.sub(move, text)


def _column(fixed: str, letters: str, step: int) -> str:
    if fixed:
        return fixed + letters
    number = column_number(letters) + step
    if not 1 <= number <= MAX_COLUMN:
        raise ValueError("una referencia se sale de la hoja")
    return column_letters(number)


def _row(fixed: str, digits: str, step: int) -> str:
    if fixed:
        return fixed + digits
    number = int(digits) + step
    if not 1 <= number <= MAX_ROW:
        raise ValueError("una referencia se sale de la hoja")
    return str(number)
