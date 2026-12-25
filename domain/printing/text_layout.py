"""
Dónde va el texto de una celda en el papel: sus líneas, su lado y su altura.

Los márgenes se midieron en el PDF que hace Excel de styles.xlsx y printing.xlsx.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from domain.printing.box import Box
from domain.printing.letters import Letter, Ruler

# La línea de la cuadrícula de la derecha y de abajo, en puntos de impresora al 100 %.
GRID = 8
# Lo libre a cada lado, como parte del ancho de una cifra.
_MARGIN = 1 / 4
SUPERSCRIPT, SUBSCRIPT = "superscript", "subscript"
_SCRIPT_SIZE = 2 / 3
_RAISED, _LOWERED = 1 / 3, 1 / 7
_RX_WORD = re.compile(r"\s*\S+\s*")
_RX_BREAK = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True, slots=True)
class Piece:
    """Un trozo de texto con una sola letra."""

    text: str
    letter: Letter
    color: str = "#000000"
    underline: str | None = None
    strike: bool = False
    script: str | None = None

    @property
    def drawn(self) -> Letter:
        """La letra con que se dibuja: la de un índice es más pequeña."""
        size = round(self.letter.size * _SCRIPT_SIZE) if self.script else self.letter.size
        return self.letter.resized(size)

    @property
    def rise(self) -> float:
        """Cuánto sube sobre la línea en que se apoya el resto."""
        if self.script == SUPERSCRIPT:
            return self.letter.size * _RAISED
        return -self.letter.size * _LOWERED if self.script == SUBSCRIPT else 0


@dataclass(frozen=True, slots=True)
class TextLine:
    """ends es que cierra un párrafo: un texto justificado no la estira."""

    pieces: tuple[Piece, ...]
    width: float
    ascent: int
    descent: int
    ends: bool = True


@dataclass(frozen=True, slots=True)
class Placement:
    """
    Cómo se coloca. side es left, center, right o justify; vertical, el nombre del archivo, y sin
    él va abajo. margin e indent van en puntos de impresora, ya con la escala; share es la escala
    de la hoja, de 0 a 1.
    """

    side: str
    vertical: str | None = None
    margin: float = 0
    indent: float = 0
    share: float = 1

    def room(self, box: Box) -> float:
        return box.width - 2 * self.margin - GRID * self.share - self.indent

    def left(self, box: Box, width: float) -> float:
        """Dónde empieza una línea de ese ancho."""
        if self.side == "right":
            return box.right - GRID * self.share - self.margin - self.indent - width
        if self.side == "center":
            return box.left + (box.width - width) / 2
        return box.left + self.margin + self.indent

    def bases(self, box: Box, lines: Sequence[TextLine], lowest: float = 0) -> list[float]:
        """
        La línea en que se apoya cada una. lowest es lo que baja la letra más grande de la fila: los
        textos que van abajo se apoyan todos en la misma línea.
        """
        gap = GRID * self.share
        height = sum(line.ascent + line.descent + gap for line in lines) - gap
        spare = box.height - gap - height
        top = box.top
        if self.vertical in ("center", "distributed"):
            top += spare / 2
        elif is_low(self.vertical):
            top += spare - max(lowest - lines[-1].descent, 0)
        found = []
        for line in lines:
            found.append(top + line.ascent)
            top += line.ascent + line.descent + gap
        return found


def margin_of(letter: Letter, ruler: Ruler) -> int:
    """Lo libre a cada lado de una celda con esa letra."""
    return math.ceil(ruler.width("0", letter) * _MARGIN)


def is_low(vertical: str | None) -> bool:
    """Si va abajo, que es donde va sin decir nada."""
    return vertical not in ("center", "distributed", "top", "justify")


def lines_of(
    pieces: Sequence[Piece], ruler: Ruler, room: float | None, normal: Letter
) -> list[TextLine]:
    """
    Las líneas de un texto. Con room se parte donde no cabe; sin él va en una y, como en Excel, los
    saltos no se ven. normal es la letra de una línea vacía.
    """
    if room is None:
        whole = [replace(piece, text=_RX_BREAK.sub("", piece.text)) for piece in pieces]
        return [_line([piece for piece in whole if piece.text], ruler, normal)]
    text = "".join(piece.text for piece in pieces)
    lines, start = [], 0
    for match in (*_RX_BREAK.finditer(text), None):
        end = len(text) if match is None else match.start()
        for first, last, ends in _wrapped(text, start, end, pieces, ruler, room):
            lines.append(_line(_cut(pieces, first, last), ruler, normal, ends=ends))
        start = len(text) if match is None else match.end()
    return lines


def width_of(pieces: Sequence[Piece], ruler: Ruler) -> float:
    return sum(ruler.width(piece.text, piece.drawn) for piece in pieces)


def _line(pieces: Sequence[Piece], ruler: Ruler, normal: Letter, *, ends: bool = True) -> TextLine:
    letters = [piece.letter for piece in pieces] or [normal]
    return TextLine(
        tuple(pieces),
        width_of(pieces, ruler),
        max(ruler.ascent(letter) for letter in letters),
        max(ruler.descent(letter) for letter in letters),
        ends,
    )


def _wrapped(
    text: str, start: int, end: int, pieces: Sequence[Piece], ruler: Ruler, room: float
) -> list[tuple[int, int, bool]]:
    """Comienzo y final de cada línea de un párrafo, y si es la última."""

    def fits(first: int, last: int) -> bool:
        return width_of(_cut(pieces, first, last), ruler) <= room

    if fits(start, end):
        return [(start, end, True)]
    found: list[tuple[int, int, bool]] = []
    first, reached = start, start
    # Cada palabra lleva los espacios que la siguen: al final de una línea no cuentan.
    for word in _RX_WORD.finditer(text, start, end):
        if reached > first and not fits(first, _trimmed(text, first, word.end())):
            found.append((first, _trimmed(text, first, reached), False))
            first = reached
        reached = word.end()
        while _trimmed(text, first, reached) - first > 1 and not fits(
            first, _trimmed(text, first, reached)
        ):
            last = _fitting(first, reached, fits)
            found.append((first, last, False))
            first = last
    found.append((first, max(_trimmed(text, first, end), first), True))
    return found


def _trimmed(text: str, first: int, last: int) -> int:
    while last > first and text[last - 1].isspace():
        last -= 1
    return last


def _fitting(first: int, last: int, fits) -> int:
    """Hasta dónde caben las letras de una palabra más larga que la línea; al menos una."""
    low, high = first + 1, last - 1
    while low < high:
        middle = (low + high + 1) // 2
        if fits(first, middle):
            low = middle
        else:
            high = middle - 1
    return low


def _cut(pieces: Sequence[Piece], first: int, last: int) -> list[Piece]:
    """Los trozos que tocan esa parte del texto, recortados a ella."""
    found, at = [], 0
    for piece in pieces:
        text = piece.text[max(first - at, 0) : max(last - at, 0)]
        at += len(piece.text)
        if text:
            found.append(replace(piece, text=text))
    return found
