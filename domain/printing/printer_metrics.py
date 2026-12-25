"""
Cuánto mide en la impresora, a 600 puntos por pulgada, lo que en pantalla mide unos píxeles.

Excel no usa la proporción entre 600 y 96: escala los anchos por la cifra de la letra normal y los
altos por la fila normal, cada una medida en la impresora y en la pantalla. Se midió con 150 altos y
112 anchos en Calibri 11, y con otras cinco letras (tests/fixtures/excel_pages.json).
"""

from __future__ import annotations

from dataclasses import dataclass

from domain.printing.page_setup import DOTS_PER_INCH
from domain.sheets.fonts import DEFAULT_SIZE, measure
from domain.sheets.styles import Font

POINTS_PER_INCH = 72
# De cada familia: la cifra sobre el tamaño de la letra, y la fila normal, como proporción y resto.
_FAMILIES = {"calibri": (0.507, 1.24, 6.45), "arial": (0.556, 1.15, 8.0)}
# Lo que Excel suma antes de quitar los decimales de un alto.
_NUDGE = 0.12


@dataclass(frozen=True, slots=True)
class PrinterMetrics:
    """La cifra y la fila normal de un libro: lo que miden impresas y lo que miden en pantalla."""

    printed_digit: int
    shown_digit: int
    printed_line: int
    shown_line: int

    def width(self, pixels: int) -> int:
        return _round(pixels * self.printed_digit / self.shown_digit)

    def height(self, pixels: float) -> int:
        return int(pixels * self.printed_line / self.shown_line + _NUDGE)


def printer_metrics(normal: Font) -> PrinterMetrics:
    """normal es la letra normal del libro. Una familia sin medir se cuenta como Calibri."""
    size = letter_dots(DEFAULT_SIZE if normal.size is None else normal.size)
    is_arial = (normal.name or "").casefold().startswith("arial")
    digit, ratio, extra = _FAMILIES["arial" if is_arial else "calibri"]
    shown = measure(normal)
    return PrinterMetrics(
        _round(digit * size), shown.digit, _round(ratio * size + extra), shown.line
    )


def letter_dots(points: float) -> int:
    """El tamaño de una letra impresa: Excel lo redondea a puntos enteros."""
    return max(1, _round(points * DOTS_PER_INCH / POINTS_PER_INCH))


def _round(value: float) -> int:
    return int(value + 0.5)
