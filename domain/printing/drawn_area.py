"""
Dónde caen en el papel las imágenes y las formas, y hasta qué celda llegan.

Medido en Excel con printed_drawings.xlsx.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from domain.printing.axis import Axis
from domain.printing.box import Box
from domain.printing.page_setup import DOTS_PER_INCH
from domain.printing.print_area import LineSizes
from domain.printing.printer_metrics import PrinterMetrics
from domain.sheets.drawings import Corner, Drawing, Frame
from domain.sheets.references import MAX_COLUMN

# De un píxel de pantalla a puntos de impresora, para lo que no se estira con las celdas.
DOTS_PER_PIXEL = DOTS_PER_INCH / 96


@dataclass(frozen=True, slots=True)
class Ground:
    """Las celdas sobre las que va un dibujo. share es la escala de la hoja, de 0 a 1."""

    rows: Axis
    columns: Axis
    metrics: PrinterMetrics
    share: float = 1

    def place(self, drawing: Drawing) -> Box:
        """El rectángulo de su ancla."""
        left, top = self._point(drawing.start)
        if drawing.end is None:
            # Lo que no va atado a dos celdas mide lo suyo: no se estira con ellas.
            width, height = drawing.size or (0, 0)
            each = DOTS_PER_PIXEL * self.share
            return Box(left, top, width * each, height * each)
        right, bottom = self._point(drawing.end)
        return Box(left, top, max(right - left, 0), max(bottom - top, 0))

    def _point(self, corner: Corner) -> tuple[float, float]:
        """
        Lo que se aleja de la esquina se estira igual que las celdas y no pasa del tamaño de la suya:
        en una oculta es 0.
        """
        across = self.metrics.printed_digit / self.metrics.shown_digit * self.share
        down = self.metrics.printed_line / self.metrics.shown_line * self.share
        return (
            self.columns.start(corner.column)
            + min(corner.right * across, self.columns.size(corner.column)),
            self.rows.start(corner.row) + min(corner.down * down, self.rows.size(corner.row)),
        )


def framed(place: Box, frame: Frame) -> Box:
    """El sitio de una forma dentro de su ancla."""
    return Box(
        place.left + frame.left * place.width,
        place.top + frame.top * place.height,
        frame.width * place.width,
        frame.height * place.height,
    )


def before_turning(box: Box, degrees: float) -> Box:
    """
    El rectángulo que, girado, ocupa ese sitio: cerca de 90 o 270 grados, el ancla guarda lo que
    ocupa ya girado, así que es el del mismo centro con los lados cambiados.
    """
    if not 45 <= degrees % 180 < 135:
        return box
    change = (box.width - box.height) / 2
    return Box(box.left + change, box.top - change, box.height, box.width)


def drawn_reach(
    drawings: Iterable[Drawing], sizes: LineSizes, metrics: PrinterMetrics
) -> tuple[int, int] | None:
    """La última fila y la última columna que ocupan los dibujos que se imprimen."""
    ground = Ground(Axis(1, 0, sizes.row), Axis(1, 0, sizes.column), metrics)
    last = sizes.last_row
    ends = [_reach(drawing, ground, last) for drawing in drawings if drawing.is_printed]
    if not ends:
        return None
    return max(row for row, _ in ends), max(column for _, column in ends)


def _reach(drawing: Drawing, ground: Ground, last_row: int) -> tuple[int, int]:
    """Cuenta la celda en que termina, aunque sea justo en su comienzo. El contorno no suma."""
    place, last = ground.place(drawing), drawing.end or drawing.start
    right, bottom = 0.0, 0.0
    for shape in drawing.shapes:
        box = before_turning(framed(place, shape.frame), shape.degrees)
        angle = math.radians(shape.degrees)
        across, down = abs(math.cos(angle)), abs(math.sin(angle))
        right = max(right, box.left + (box.width + box.width * across + box.height * down) / 2)
        bottom = max(bottom, box.top + (box.height + box.width * down + box.height * across) / 2)
    return (
        ground.rows.reaching(last.row, bottom, last_row),
        ground.columns.reaching(last.column, right, MAX_COLUMN),
    )
