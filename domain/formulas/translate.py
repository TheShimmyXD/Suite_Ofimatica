"""Mueve una fórmula de celda: corre sus referencias relativas y deja las fijas ($)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_letters, column_number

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

_CELL = r"\$?[A-Za-z]{1,3}\$?[0-9]{1,7}"
# Como _RX_TOKEN, pero un rango entero es una sola pieza.
_RX_AREA = re.compile(
    rf"""
      (?P<keep> "(?:[^"]|"")*" | '(?:[^']|'')*' | \[(?:[^\[\]]|\[[^\[\]]*\])*\] )
    | (?: {_CELL}(?::{_CELL})? | \$?[A-Za-z]{{1,3}}:\$?[A-Za-z]{{1,3}}
        | \$?[0-9]{{1,7}}:\$?[0-9]{{1,7}} ) (?![\w.(!\\?])
    | (?P<word> [\w.\\?]+ )
    """,
    re.VERBOSE,
)
RX_CORNER = re.compile(r"(\$?)([A-Za-z]*)(\$?)([0-9]*)")
BROKEN = "#REF!"
# $, letras, $ y número; vacío lo que falta en una fila o columna entera.
Corner = tuple[str, str, str, str]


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


def copy_formula(
    text: str, rows: int, columns: int, *, wraps: bool = False, sorts: bool = False
) -> str:
    """
    La fórmula al copiarla esas filas abajo y columnas a la derecha, como la escribe Excel.

    Lo que se sale de la hoja queda en #REF!; con wraps, como en reglas y validaciones, vuelve a
    entrar por el otro lado. Al ordenar (sorts), lo que lleva una hoja delante no se corre, aunque
    sea la misma. En un rango que se cruza ($A$10:A10 copiada hacia arriba) va delante
    la esquina de arriba.
    """

    def move(match: re.Match[str]) -> str:
        if match["word"] or match["keep"]:
            return match.group()
        if sorts and text[: match.start()].endswith("!"):
            return match.group()
        try:
            corners = [
                _moved_corner(*corner, rows, columns, wraps)
                for corner in RX_CORNER.findall(match.group())
                if any(corner)
            ]
        except ValueError:
            return BROKEN
        return write_area(corners)

    return _RX_AREA.sub(move, text)


@dataclass(frozen=True, slots=True)
class Turn:
    """Copiar source y pegarla traspuesta desde esa fila y columna."""

    source: Area
    row: int
    column: int

    def spot(self, row: int, column: int) -> tuple[int, int]:
        """Dónde queda una celda, también si es de fuera de lo copiado."""
        return self.row + column - self.source.left, self.column + row - self.source.top


def turn_formula(text: str, turn: Turn) -> str:
    """
    La fórmula al pegarla traspuesta: sus filas pasan a columnas y sus $ cambian de lado.

    Lo fijo que no está entre lo copiado no cambia, ni siquiera a medias ($A2).
    """

    def move(match: re.Match[str]) -> str:
        if match["word"] or match["keep"]:
            return match.group()
        corners = [corner for corner in RX_CORNER.findall(match.group()) if any(corner)]
        # Con una hoja delante, Excel lo toma por algo de fuera de lo copiado.
        if text[: match.start()].endswith("!") and "$" in match.group():
            return match.group()
        try:
            if not (corners[0][1] and corners[-1][3]):
                return _turned_line(match.group(), corners, turn)
            return write_area([_turned_corner(corner, turn) for corner in corners])
        except ValueError:
            return BROKEN

    return _RX_AREA.sub(move, text)


def _turned_corner(corner: Corner, turn: Turn) -> Corner:
    fixed_column, letters, fixed_row, digits = corner
    row, column = int(digits), column_number(letters)
    if (fixed_column or fixed_row) and not turn.source.overlaps(Area(row, column, row, column)):
        return corner
    row, column = turn.spot(row, column)
    _check(row, column)
    return fixed_row, column_letters(column), fixed_column, str(row)


def _turned_line(text: str, corners: Sequence[Corner], turn: Turn) -> str:
    """Una columna entera pasa a ser una fila, desde donde queda su primera celda."""
    by_columns = bool(corners[0][1])
    if by_columns:
        lines = [column_number(corner[1]) for corner in corners]
        first = Area(1, lines[0], 1, lines[0])
    else:
        lines = [int(corner[3]) for corner in corners]
        first = Area(lines[0], 1, lines[0], 1)
    # En una fila entera el signo queda en el sitio del de la columna.
    signs = [corner[0] for corner in corners]
    if any(signs) and not turn.source.overlaps(first):
        return text
    if by_columns:
        spots = [turn.spot(1, line) for line in lines]
        start, new = spots[0][1], [row for row, _ in spots]
        for row in new:
            _check(row, start)
        if start == 1:
            return ":".join(f"{sign}{row}" for sign, row in zip(signs, new, strict=True))
        ends = column_letters(start), column_letters(MAX_COLUMN)
        return ":".join(f"${end}{s}{row}" for end, s, row in zip(ends, signs, new, strict=True))
    spots = [turn.spot(line, 1) for line in lines]
    start, new = spots[0][0], [column for _, column in spots]
    for column in new:
        _check(start, column)
    names = [column_letters(column) for column in new]
    if start == 1:
        return ":".join(f"{sign}{name}" for sign, name in zip(signs, names, strict=True))
    ends = start, MAX_ROW
    return ":".join(f"{s}{name}${end}" for name, s, end in zip(names, signs, ends, strict=True))


def _check(row: int, column: int) -> None:
    if not (1 <= row <= MAX_ROW and 1 <= column <= MAX_COLUMN):
        raise ValueError("una referencia se sale de la hoja")


def write_area(corners: Sequence[Corner]) -> str:
    """Las esquinas de una referencia, con la menor de cada lado delante y su $ con ella."""
    if len(corners) == 1:
        return "".join(corners[0])
    first, last = corners
    if first[1] and column_number(first[1]) > column_number(last[1]):
        first, last = (*last[:2], *first[2:]), (*first[:2], *last[2:])
    if first[3] and int(first[3]) > int(last[3]):
        first, last = (*first[:2], *last[2:]), (*last[:2], *first[2:])
    return f"{''.join(first)}:{''.join(last)}"


def _moved_corner(
    fixed_column: str,
    letters: str,
    fixed_row: str,
    digits: str,
    rows: int,
    columns: int,
    wraps: bool,
) -> Corner:
    """En una fila entera, $5, el signo cae en el sitio del de la columna."""
    if not letters:
        fixed_column, fixed_row = "", fixed_column or fixed_row
    left = _column(fixed_column, letters, columns, wraps) if letters else ""
    right = _row(fixed_row, digits, rows, wraps) if digits else ""
    return (
        fixed_column,
        left.removeprefix("$"),
        fixed_row,
        right.removeprefix("$"),
    )


def _column(fixed: str, letters: str, step: int, wraps: bool = False) -> str:
    if fixed:
        return fixed + letters
    number = column_number(letters) + step
    if wraps:
        number = (number - 1) % MAX_COLUMN + 1
    if not 1 <= number <= MAX_COLUMN:
        raise ValueError("una referencia se sale de la hoja")
    return column_letters(number)


def _row(fixed: str, digits: str, step: int, wraps: bool = False) -> str:
    if fixed:
        return fixed + digits
    number = int(digits) + step
    if wraps:
        number = (number - 1) % MAX_ROW + 1
    if not 1 <= number <= MAX_ROW:
        raise ValueError("una referencia se sale de la hoja")
    return str(number)
