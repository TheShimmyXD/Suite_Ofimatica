"""La letra con que se imprime un texto y lo que hace falta saber de ella para colocarlo."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Letter:
    """size va en puntos de impresora."""

    family: str
    size: int
    bold: bool = False
    italic: bool = False

    def resized(self, size: int) -> Letter:
        return replace(self, size=max(size, 1))


class Ruler(Protocol):
    """Cuánto ocupa un texto, en puntos de impresora."""

    def width(self, text: str, letter: Letter) -> float: ...

    def ascent(self, letter: Letter) -> int:
        """De la línea en que se apoya el texto a lo más alto."""
        ...

    def descent(self, letter: Letter) -> int: ...
