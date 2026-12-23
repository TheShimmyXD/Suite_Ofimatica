"""Posiciones y rangos. Filas y columnas se cuentan desde 1, como en Excel."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

# Límites de una hoja de Excel (ECMA-376, parte 1, 18.3.1.73 y 18.3.1.13).
MAX_ROW = 1_048_576
MAX_COLUMN = 16_384
_LETTERS = 26
_RX_CELL = re.compile(r"\$?([A-Za-z]{1,3})\$?([1-9][0-9]{0,6})")


@lru_cache(maxsize=MAX_COLUMN)
def column_number(letters: str) -> int:
    """A -> 1, Z -> 26, AA -> 27."""
    number = 0
    for letter in letters.upper():
        number = number * _LETTERS + ord(letter) - ord("A") + 1
    return number


@lru_cache(maxsize=MAX_COLUMN)
def column_letters(number: int) -> str:
    """1 -> A, 26 -> Z, 27 -> AA."""
    letters = ""
    while number > 0:
        number, rest = divmod(number - 1, _LETTERS)
        letters = chr(ord("A") + rest) + letters
    return letters


def parse_cell(text: str) -> tuple[int, int]:
    """'B3' -> (3, 2): fila y columna. ValueError si no es una celda de la hoja."""
    match = _RX_CELL.fullmatch(text)
    if match:
        row, column = int(match.group(2)), column_number(match.group(1))
        if row <= MAX_ROW and column <= MAX_COLUMN:
            return row, column
    raise ValueError(f"'{text}' no es una celda")


@dataclass(frozen=True, slots=True)
class Area:
    """Rectángulo de celdas, con los cuatro bordes incluidos."""

    top: int
    left: int
    bottom: int
    right: int

    @classmethod
    def parse(cls, text: str) -> Area:
        """'A1:C5' o 'B2'. Las esquinas pueden venir en cualquier orden."""
        first, _, last = text.partition(":")
        row_a, column_a = parse_cell(first)
        row_b, column_b = parse_cell(last or first)
        return cls(
            min(row_a, row_b), min(column_a, column_b), max(row_a, row_b), max(column_a, column_b)
        )

    def overlaps(self, other: Area) -> bool:
        return (
            self.top <= other.bottom
            and other.top <= self.bottom
            and self.left <= other.right
            and other.left <= self.right
        )

    def contains(self, other: Area) -> bool:
        return (
            self.top <= other.top
            and self.left <= other.left
            and other.bottom <= self.bottom
            and other.right <= self.right
        )

    def meeting(self, other: Area) -> Area | None:
        """Lo que tienen en común, o None."""
        if not self.overlaps(other):
            return None
        return Area(
            max(self.top, other.top),
            max(self.left, other.left),
            min(self.bottom, other.bottom),
            min(self.right, other.right),
        )

    def __str__(self) -> str:
        first = f"{column_letters(self.left)}{self.top}"
        last = f"{column_letters(self.right)}{self.bottom}"
        return first if first == last else f"{first}:{last}"
