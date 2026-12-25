"""Las imágenes, formas y cuadros de texto de una página del PDF."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace

from app.page_painter import PAPER, Pane
from app.page_text import INK
from domain.printing.box import Box
from domain.printing.drawn_area import DOTS_PER_PIXEL, Ground, before_turning, framed
from domain.printing.letters import Letter
from domain.printing.paging import INSET
from domain.printing.printer_metrics import PrinterMetrics
from domain.printing.text_layout import Piece, TextLine, lines_of
from domain.sheets.drawings import Drawing, Paragraph, Shape, TextBox
from services.printing.pdf_canvas import PdfCanvas

MISSING = "#8a9296"
_LINE = "line"


class DrawingPainter:
    def __init__(
        self,
        canvas: PdfCanvas,
        metrics: PrinterMetrics,
        part: Callable[[str], bytes | None],
        share: float,
        is_black_and_white: bool = False,
    ) -> None:
        """part da el contenido de una parte del libro, como una imagen."""
        self._canvas, self._metrics, self._part, self._share = canvas, metrics, part, share
        self._is_black_and_white = is_black_and_white

    def paint(self, drawings: Sequence[Drawing], pane: Pane) -> None:
        ground = Ground(pane.row_axis, pane.column_axis, self._metrics, self._share)
        # Los dibujos se cuentan desde el margen y las celdas empiezan después, a cualquier escala.
        seen = pane.box(pane.area).grown(left=INSET, top=INSET)
        with self._canvas.clipped(seen):
            for drawing in drawings:
                if not drawing.is_printed:
                    continue
                place = ground.place(drawing)
                place = replace(place, left=place.left - INSET, top=place.top - INSET)
                for shape in drawing.shapes:
                    box = framed(place, shape.frame)
                    if _touches(box, seen, shape):
                        self._paint_shape(self._in_black(shape), box)

    def _in_black(self, shape: Shape) -> Shape:
        """En blanco y negro, Excel deja las formas con relleno blanco y contorno y texto negros."""
        if not self._is_black_and_white:
            return shape
        fills = shape.fill is not None or shape.gradient is not None
        line, text = shape.outline, shape.text
        return replace(
            shape,
            fill=PAPER if fills else None,
            gradient=None,
            outline=line and replace(line, color=INK),
            text=text and replace(text, paragraphs=tuple(map(_inked, text.paragraphs))),
        )

    def _paint_shape(self, shape: Shape, box: Box) -> None:
        box = before_turning(box, shape.degrees)
        flips = {"across": shape.flip_across, "down": shape.flip_down}
        with self._canvas.turned(box, shape.degrees, **flips):
            self._paint_body(shape, box)
        if shape.text is not None:
            # El texto gira con la forma, pero no se voltea.
            with self._canvas.turned(box, shape.degrees, across=False, down=False):
                self._paint_text(shape.text, box)

    def _paint_body(self, shape: Shape, box: Box) -> None:
        radius = min(shape.radius, 0.5) * min(box.width, box.height)
        if shape.kind != _LINE and shape.gradient is not None:
            self._canvas.shade(
                box, shape.gradient.degrees, shape.gradient.stops, shape.kind, radius
            )
        elif shape.kind != _LINE and shape.fill is not None:
            self._canvas.shape(shape.kind, box, fill=shape.fill, radius=radius)
        if shape.picture is not None:
            data = self._part(shape.picture.part)
            if data is None or not self._canvas.picture(data, box, shape.picture.crop):
                self._paint_missing(box)
        if shape.outline is not None:
            width = max(shape.outline.width * DOTS_PER_PIXEL * self._share, 1)
            self._canvas.shape(shape.kind, box, line=(width, shape.outline.color), radius=radius)

    def _paint_missing(self, box: Box) -> None:
        """El sitio de una imagen que la suite no sabe mostrar."""
        line = (DOTS_PER_PIXEL * self._share, MISSING)
        self._canvas.shape("rect", box, line=line)
        self._canvas.shape(_LINE, box, line=line)

    def _paint_text(self, text: TextBox, box: Box) -> None:
        left, top, right, bottom = (side * DOTS_PER_PIXEL * self._share for side in text.margins)
        inner = box.grown(-left, -top, -right, -bottom)
        lines = [
            (line, paragraph.align)
            for paragraph in text.paragraphs
            for line in self._lines(paragraph, inner.width if text.wrap else None)
        ]
        spare = inner.height - sum(line.ascent + line.descent for line, _ in lines)
        y = inner.top + {"ctr": spare / 2, "b": spare}.get(text.anchor, 0)
        # Lo que no se corta en un sentido llega hasta donde haga falta.
        far = 10 * (box.width + box.height)
        across, down = (0 if cuts else far for cuts in text.clips)
        with self._canvas.clipped(box.grown(across, down, across, down)):
            for line, align in lines:
                free = inner.width - line.width
                x = inner.left + {"ctr": free / 2, "r": free}.get(align, 0)
                for piece in line.pieces:
                    self._canvas.text(piece.text, x, y + line.ascent, piece.letter, piece.color)
                    width = self._canvas.fonts.width(piece.text, piece.letter)
                    self._decorate(piece, x, y + line.ascent, width)
                    x += width
                y += line.ascent + line.descent

    def _decorate(self, piece: Piece, left: float, base: float, width: float) -> None:
        size = piece.letter.size
        for shows, y in ((piece.underline, base + size * 0.1), (piece.strike, base - size * 0.25)):
            if shows:
                self._canvas.fill(Box(left, y, width, max(size * 0.06, 1)), piece.color)

    def _lines(self, paragraph: Paragraph, room: float | None) -> list[TextLine]:
        def letter(size: float, family: str = "Calibri", bold: bool = False, italic: bool = False):
            return Letter(family, max(round(size * DOTS_PER_PIXEL * self._share), 1), bold, italic)

        pieces = [
            Piece(
                run.text, letter(run.size, run.family, run.bold, run.italic), run.color,
                "single" if run.underline else None, run.strike,
            )
            for run in paragraph.runs
        ]  # fmt: skip
        # Sin ajuste, los saltos escritos sí parten la línea.
        wide = float("inf") if room is None else room
        return lines_of(pieces, self._canvas.fonts, wide, letter(paragraph.size))


def _touches(box: Box, seen: Box, shape: Shape) -> bool:
    """Con lo que puede salirse por el giro o por su texto."""
    spare = (box.width + box.height) / 2 if shape.degrees or shape.text else 0
    return (
        box.left - spare < seen.right
        and box.right + spare > seen.left
        and box.top - spare < seen.bottom
        and box.bottom + spare > seen.top
    )


def _inked(paragraph: Paragraph) -> Paragraph:
    return replace(paragraph, runs=tuple(replace(run, color=INK) for run in paragraph.runs))
