"""El texto de las celdas en una página: con su letra, dentro de su celda o sobre las vecinas vacías."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from app.cell_look import StyleView
from app.desk_views import CellView
from domain.printing.box import Box
from domain.printing.letters import Letter
from domain.printing.paging import scaled
from domain.printing.printer_metrics import PrinterMetrics, letter_dots
from domain.printing.text_layout import (
    GRID,
    Piece,
    Placement,
    TextLine,
    lines_of,
    margin_of,
    width_of,
)
from services.printing.pdf_canvas import PdfCanvas

INK = "#000000"
_PIXELS_PER_POINT = 96 / 72
_FULL = 100
# Cuántas veces se repite la reducción de un texto que se encoge: no es exactamente proporcional.
_SHRINKS = 4
# Lo que baja el subrayado y sube el tachado, como parte del tamaño de la letra, y su grosor.
_UNDER, _ACROSS, _THICK = 0.12, 0.26, 0.06

# Cuánto hay libre a cada lado de la celda, hasta lo que se pide.
FreeSpace = Callable[[str, float], float]


class TextPainter:
    def __init__(self, canvas: PdfCanvas, metrics: PrinterMetrics, scale: int) -> None:
        """scale es la de la hoja, en porcentaje."""
        self._canvas, self._ruler = canvas, canvas.fonts
        self._metrics, self._scale, self._share = metrics, scale, scale / _FULL

    def descent(self, cell: CellView, style: StyleView) -> int:
        """Lo que baja la letra más grande de la celda."""
        pieces = self._pieces(
            cell, style, self._letter(style.family, style.points, style.bold, style.italic)
        )
        return max(self._ruler.descent(piece.letter) for piece in pieces)

    def paint(
        self,
        cell: CellView,
        style: StyleView,
        box: Box,
        free: FreeSpace,
        lowest: float = 0,
        seen: Box | None = None,
    ) -> None:
        """
        free no se usa con un número ni con un texto que se ajusta: no se salen de su celda. lowest
        es lo que baja la letra más grande de la fila. Lo que no llega a seen no se escribe.
        """
        if not cell.text:
            return
        side = side_of(cell, style)
        # Excel no encoge la sangría con la escala.
        indent = self._metrics.width(style.indent) if style.indent else 0
        normal = self._letter(style.family, style.points, style.bold, style.italic)
        margin = margin_of(normal, self._ruler)
        place = Placement(side, style.vertical, margin, indent, self._share)
        room = place.room(box)
        pieces = self._pieces(cell, style, normal)
        wraps = cell.kind == "text" and (style.wrap or style.horizontal == "justify")
        if cell.fill is not None:
            with self._canvas.clipped(self._inside(box)):
                self._paint_filled(cell, place, box, pieces[0], lowest)
            return
        lines = lines_of(pieces, self._ruler, room if wraps else None, normal)
        extra = 0 if wraps else lines[0].width - room
        if extra > 0 and style.shrink:
            lines = [self._shrunk(pieces, normal, room)]
        clip = box
        if extra > 0 and not style.shrink and cell.kind == "text":
            clip = self._spread_out(box, side, extra, free)
        # Un número ya viene a la medida de su celda: si aquí sale un poco más ancho, se estrecha.
        most = 0 if cell.kind == "text" and not style.shrink else max(room, 1)
        if seen is not None and (clip.right <= seen.left or clip.left >= seen.right):
            return
        with self._canvas.clipped(self._inside(clip)):
            for line, base in zip(lines, place.bases(box, lines, lowest), strict=True):
                if side == "justify" and not line.ends:
                    self._paint_spread(line, place.left(box, line.width), base, room)
                else:
                    width = min(line.width, most) if most else line.width
                    self.paint_line(line, place.left(box, width), base, most)

    def paint_line(self, line: TextLine, left: float, base: float, most: float = 0) -> None:
        """Con most, los trozos se estrechan para que quepan en ese ancho."""
        share = min(most / line.width, 1) if most and line.width else 1
        for piece in line.pieces:
            width = self._ruler.width(piece.text, piece.drawn) * share
            y = base - piece.rise
            self._canvas.text(piece.text, left, y, piece.drawn, piece.color, width)
            self._paint_decoration(piece, left, y, width)
            left += width

    def _letter(self, family: str, points: float, bold: bool, italic: bool) -> Letter:
        return Letter(family, max(scaled(letter_dots(points), self._scale), 1), bold, italic)

    def _pieces(self, cell: CellView, style: StyleView, normal: Letter) -> list[Piece]:
        color = cell.color or style.color or INK
        if not cell.runs:
            return [Piece(cell.text, normal, color, style.underline, style.strike)]
        return [
            Piece(
                run.text,
                self._letter(run.family, run.size / _PIXELS_PER_POINT, run.bold, run.italic),
                run.color or color, run.underline, run.strike, run.script,
            )
            for run in cell.runs
        ]  # fmt: skip

    def _shrunk(self, pieces: list[Piece], normal: Letter, room: float) -> TextLine:
        """La letra más pequeña con que el texto cabe en una línea."""
        for _ in range(_SHRINKS):
            line = lines_of(pieces, self._ruler, None, normal)[0]
            if line.width <= room or line.width == 0:
                break
            share = max(room, 1) / line.width
            pieces = [
                Piece(
                    piece.text, piece.letter.resized(int(piece.letter.size * share)), piece.color,
                    piece.underline, piece.strike, piece.script,
                )
                for piece in pieces
            ]  # fmt: skip
        return lines_of(pieces, self._ruler, None, normal)[0]

    def _spread_out(self, box: Box, side: str, extra: float, free: FreeSpace) -> Box:
        """La celda más lo que el texto ocupa de las vecinas vacías; centrado, por los dos lados."""
        wanted = (extra / 2 if side == "center" else extra) + GRID * self._share
        left = 0 if side in ("left", "justify") else free("left", wanted)
        right = 0 if side == "right" else free("right", wanted)
        return box.grown(left=left, right=right)

    def _inside(self, box: Box) -> Box:
        """Sin la línea de la cuadrícula."""
        gap = GRID * self._share
        return Box(box.left, box.top, box.width - gap, box.height - gap)

    def _paint_spread(self, line: TextLine, left: float, base: float, room: float) -> None:
        """Las palabras repartidas en todo el ancho."""
        words = [
            Piece(word, piece.letter, piece.color, piece.underline, piece.strike, piece.script)
            for piece in line.pieces
            for word in re.findall(r"\S+", piece.text)
        ]
        widths = [width_of([word], self._ruler) for word in words]
        gap = (room - sum(widths)) / (len(words) - 1) if len(words) > 1 else 0
        for word, width in zip(words, widths, strict=True):
            self._canvas.text(word.text, left, base - word.rise, word.drawn, word.color)
            left += width + gap

    def _paint_filled(
        self, cell: CellView, place: Placement, box: Box, piece: Piece, lowest: float
    ) -> None:
        """El formato contable: el signo a la izquierda, el número a la derecha y el relleno."""
        assert cell.fill is not None
        index, filler = cell.fill
        before, after = cell.text[:index], cell.text[index:]
        letter, color = piece.letter, piece.color
        line = lines_of([piece], self._ruler, None, letter)
        base = place.bases(box, line, lowest)[0]
        left = replace(place, side="left").left(box, 0)
        width = self._ruler.width(after, letter)
        right = replace(place, side="right").left(box, width)
        self._canvas.text(before, left, base, letter, color)
        self._canvas.text(after, right, base, letter, color)
        start = left + self._ruler.width(before, letter)
        each = self._ruler.width(filler, letter)
        times = int((right - start) / each) if each else 0
        if filler.strip() and times > 0:
            self._canvas.text(filler * times, start, base, letter, color)

    def _paint_decoration(self, piece: Piece, left: float, base: float, width: float) -> None:
        size, color = piece.drawn.size, piece.color
        thick = max(size * _THICK, 1)

        def line(y: float) -> None:
            self._canvas.fill(Box(left, y, width, thick), color)

        if piece.underline is not None:
            line(base + size * _UNDER)
            if piece.underline.startswith("double"):
                line(base + size * _UNDER + 2 * thick)
        if piece.strike:
            line(base - size * _ACROSS)


def side_of(cell: CellView, style: StyleView) -> str:
    """Sin alineación propia: números a la derecha; lógicos y errores al centro."""
    if style.horizontal in ("left", "right", "center", "justify"):
        return style.horizontal
    if style.horizontal in ("centerContinuous", "distributed"):
        return "center"
    if style.horizontal == "fill":
        return "left"
    return {"number": "right", "text": "left"}.get(cell.kind, "center")
