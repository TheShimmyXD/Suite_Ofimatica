"""Las notas de una hoja: qué dicen, de quién son y cómo se cambia su texto."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from domain.sheets.cells import TextRun
from domain.sheets.drawings import Corner
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

# Lo que cabe en una celda (ECMA-376, ST_Xstring no lo limita; Excel corta ahí el texto).
MAX_TEXT = 32_767

# Cómo pone Excel la caja de una nota nueva, en píxeles (medido el 2026-12-23): su tamaño, lo que
# se aleja de la celda, lo que sube y lo que queda libre en los bordes de la hoja.
NEW_SIZE = (144, 79)
_GAP = 15
_RISE = 10
_TOP_GAP = 2
_BOTTOM_GAP = 12

# El tamaño en píxeles de una fila o columna; 0 si está oculta.
SizeOf = Callable[[int], int]


@dataclass(frozen=True, slots=True)
class NoteBox:
    """
    La caja de una nota: su color de fondo, #rrggbb, y si se ve sin esperar al ratón. corners son
    sus dos esquinas y size su tamaño en píxeles; el archivo puede no decir alguna de las dos cosas.
    """

    fill: str
    always_shown: bool = False
    corners: tuple[Corner, Corner] | None = None
    size: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class Note:
    """La nota de una celda. Sin box, el archivo no dice dónde va su caja."""

    row: int
    column: int
    author: str
    runs: tuple[TextRun, ...]
    box: NoteBox | None

    @property
    def text(self) -> str:
        return "".join(run.text for run in self.runs)


def place_box(
    cell: Area, row_size: SizeOf, column_size: SizeOf, size: tuple[int, int] = NEW_SIZE
) -> tuple[Corner, Corner]:
    """
    Las esquinas de la caja de una nota nueva: a la derecha de su celda o, si no cabe, a la
    izquierda. cell es la celda, o la combinada entera.
    """
    width, height = size
    left = _walk(cell.right + 1, _GAP, column_size, MAX_COLUMN)
    right = left and _walk(*left, column_size, MAX_COLUMN, width)
    if not left or not right:
        right = _walk(cell.left, -_GAP, column_size, MAX_COLUMN) or (1, 0)
        left = _walk(*right, column_size, MAX_COLUMN, -width) or (1, 0)
    top = _walk(cell.top, -_RISE, row_size, MAX_ROW) or (1, _TOP_GAP)
    bottom = _walk(*top, row_size, MAX_ROW, height)
    if not bottom:
        bottom = _walk(MAX_ROW, row_size(MAX_ROW) - _BOTTOM_GAP, row_size, MAX_ROW) or (MAX_ROW, 0)
        top = _walk(*bottom, row_size, MAX_ROW, -height) or (1, 0)
    return Corner(top[0], left[0], top[1], left[1]), Corner(
        bottom[0], right[0], bottom[1], right[1]
    )


def box_pixels(
    corners: tuple[Corner, Corner], row_size: SizeOf, column_size: SizeOf
) -> tuple[int, int]:
    """
    El ancho y el alto de una caja entre sus dos esquinas. Lo que una se aleja del borde de su
    celda no pasa de lo que mide: en una columna oculta, nada (Excel, 2026-12-23).
    """

    def length(first: int, start: float, last: int, end: float, size: SizeOf) -> int:
        lines = sum(size(line) for line in range(first, last))
        return round(lines + min(end, size(last)) - min(start, size(first)))

    start, end = corners
    return (
        length(start.column, start.right, end.column, end.right, column_size),
        length(start.row, start.down, end.row, end.down, row_size),
    )


def _walk(
    line: int, offset: int, size: SizeOf, count: int, step: int = 0
) -> tuple[int, int] | None:
    """
    La fila o columna y el píxel a los que se llega desde un punto; None si queda fuera de la
    hoja. Se camina desde ahí y no desde el comienzo, que puede estar a un millón de filas.
    """
    offset += step
    while offset < 0:
        line -= 1
        if line < 1:
            return None
        offset += size(line)
    while line <= count:
        if offset < (own := size(line)):
            return line, offset
        offset -= own
        line += 1
    return None


def spread_text(pieces: Sequence[str], text: str) -> list[str]:
    """
    Reparte un texto cambiado entre los tramos que había, para que cada uno siga con su letra.
    Lo que no cambió queda en su tramo y lo escrito toma la letra de lo que tiene antes; al
    comienzo, la de lo que sigue. Un tramo del que no queda nada sale vacío.
    """
    old = "".join(pieces)
    start = _shared(old, text)
    end = _shared(old[start:][::-1], text[start:][::-1])
    first, last = start, len(old) - end
    written = text[start : len(text) - end]
    found, position, is_placed = [], 0, False
    for piece in pieces:
        begin, position = position, position + len(piece)
        kept_before = piece[: max(first - begin, 0)]
        kept_after = piece[max(last - begin, 0) :]
        # El tramo donde está la última letra antes de lo escrito, o el primero que tenga algo.
        if not is_placed and piece and position >= first:
            kept_before, is_placed = kept_before + written, True
        found.append(kept_before + kept_after)
    if not is_placed and found:
        found[-1] += written
    return found


def _shared(one: str, other: str) -> int:
    """Cuántas letras iguales tienen al comienzo."""
    count = 0
    for left, right in zip(one, other, strict=False):
        if left != right:
            break
        count += 1
    return count
