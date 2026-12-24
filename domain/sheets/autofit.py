"""
A qué ancho deja Excel una columna al autoajustarla (doble clic en su borde).

Cada carácter mide píxeles enteros, distintos de los que cuenta para partir un texto en líneas.
Medido letra por letra en el Excel 2024 del autor: domain/sheets/autofit_widths.py.
"""

from __future__ import annotations

import math
from functools import lru_cache

from domain.sheets.autofit_widths import CHARACTERS, TABLES
from domain.sheets.fonts import DEFAULT_FAMILY, DEFAULT_SIZE, measure
from domain.sheets.styles import Font

# Pasados los primeros 70 píxeles, uno más por cada 35: 10 y 5 cifras de Calibri 11.
_STEP, _FREE_STEPS = 35, 2
# Lo que mide un carácter que no está en la tabla.
_UNKNOWN = "0"


def fitted_pixels(text: str, font: Font, *, is_general: bool = False) -> int:
    """
    Los píxeles que pide una línea de texto, con sus márgenes. is_general es un número con
    formato General: ahí cada signo ocupa al menos una cifra, salvo el menos del comienzo.
    """
    margin, widths = _table(font)
    sizes = [widths.get(character, widths[_UNKNOWN]) for character in text]
    if is_general:
        start = text.startswith("-")
        sizes[start:] = [max(size, widths[_UNKNOWN]) for size in sizes[start:]]
    length = sum(sizes)
    return length + max(0, length // _STEP - _FREE_STEPS) + margin


@lru_cache(maxsize=256)
def _table(font: Font) -> tuple[int, dict[str, int]]:
    """El margen y lo que mide cada carácter de esa letra."""
    name = (font.name or DEFAULT_FAMILY).lower()
    size = DEFAULT_SIZE if font.size is None else font.size
    found = TABLES.get((name, size, font.bold, font.italic))
    if found is not None:
        margin, text = found
        sizes = (int(text[i : i + 2], 16) for i in range(0, len(text), 2))
        return margin, dict(zip(CHARACTERS, sizes, strict=True))
    # Sin medir: los avances de la fuente, redondeados.
    ruler = measure(font)
    margin = 2 * math.ceil(ruler.digit / 4) + 3
    return margin, {character: ruler.text(character) for character in CHARACTERS}


def longest_line(text: str, font: Font, width: int) -> int:
    """Los píxeles que pide un texto partido en una columna de ese ancho: los de su línea mayor."""
    lines = [line for part in text.split("\n") for line in _broken(part, font, width)]
    return max(fitted_pixels(line, font) for line in lines)


def _broken(text: str, font: Font, width: int) -> list[str]:
    """Un párrafo en líneas. Los espacios del final de cada una no cuentan."""
    lines, line = [], ""
    for word in text.split(" "):
        longer = f"{line} {word}" if line else word
        if line and fitted_pixels(longer, font) > width:
            lines.append(line)
            longer = word
        line = longer
        # Una palabra más ancha que la columna se parte por letras.
        while len(line) > 1 and fitted_pixels(line, font) > width:
            end = next(
                n
                for n in range(len(line) - 1, 0, -1)
                if n == 1 or fitted_pixels(line[:n], font) <= width
            )
            lines.append(line[:end])
            line = line[end:]
    return [*lines, line]
