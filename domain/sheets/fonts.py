"""
Cuánto ocupa un texto en una celda, en píxeles, como lo cuenta Excel a 96 ppp.

La regla salió de comparar las medidas de las fuentes con tests/fixtures/excel_display.json:
cada carácter se redondea a píxeles enteros con el tamaño de la letra también redondeado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from domain.sheets.font_widths import FIRST, WIDTHS
from domain.sheets.styles import Font

DEFAULT_FAMILY = "Calibri"
DEFAULT_SIZE = 11.0
_PIXELS_PER_POINT = 96 / 72
_THOUSAND = 1000
# Arial Narrow es Arial al 82 %.
_NARROW = 0.82
# Alto de línea: sobre el tamaño de la letra, y lo que Excel le suma en píxeles.
_LINES = {"calibri": (1.268, 1.0), "arial": (1.228, 1.05)}
# Los que no están en la tabla (tildes, símbolos) se cuentan como una cifra.
_LIKE_A_DIGIT = "0"


@dataclass(frozen=True, slots=True)
class FontMeasure:
    """pixels es el tamaño de la letra; digit, el ancho de una cifra; line, el alto de línea."""

    pixels: int
    digit: int
    line: int
    _widths: tuple[int, ...]
    _scale: float

    @property
    def padding(self) -> int:
        """Los márgenes y la línea que lleva cada columna (ECMA-376, parte 1, 18.3.1.13)."""
        return 2 * math.ceil(self.digit / 4) + 1

    def text(self, text: str) -> int:
        return sum(self._character(character) for character in text)

    def _character(self, character: str) -> int:
        # El signo de pesos mide lo mismo que una cifra, también donde la regla no se cumple.
        if character.isdigit() or character == "$":
            return self.digit
        index = ord(character) - FIRST
        if not 0 <= index < len(self._widths):
            index = ord(_LIKE_A_DIGIT) - FIRST
        return _round(self._widths[index] * self._scale)


@lru_cache(maxsize=256)
def measure(font: Font) -> FontMeasure:
    name = (font.name or DEFAULT_FAMILY).casefold()
    size = DEFAULT_SIZE if font.size is None else font.size
    # Una fuente sin medidas se cuenta como Calibri.
    family = "arial" if name.startswith("arial") else "calibri"
    pixels = max(1, _round(size * _PIXELS_PER_POINT))
    scale = pixels / _THOUSAND * (_NARROW if name == "arial narrow" else 1)
    widths = WIDTHS[family][font.bold]
    digit = _round(widths[ord("0") - FIRST] * scale)
    if family == "calibri" and size == DEFAULT_SIZE:
        # La única medida que se sale de la regla: daría 8.
        digit = 7
    ratio, extra = _LINES[family]
    line = _round(ratio * pixels + extra)
    return FontMeasure(pixels, max(1, digit), line, widths, scale)


def _round(value: float) -> int:
    return math.floor(value + 0.5)
