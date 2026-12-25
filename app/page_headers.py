"""El encabezado y el pie de cada página, y los números de fila y letras de columna impresos."""

from __future__ import annotations

from app.page_painter import THIN, Pane
from app.page_text import INK, TextPainter
from domain.printing.box import Box
from domain.printing.header_text import HeaderFont, HeaderRun, PageFacts, header_parts, texts_of
from domain.printing.letters import Letter
from domain.printing.page_setup import PageSetup, dots, paper_dots
from domain.printing.paging import FULL_SCALE, INSET, scaled
from domain.printing.printer_metrics import letter_dots
from domain.printing.text_layout import GRID, Piece, TextLine, lines_of
from domain.sheets.fonts import DEFAULT_FAMILY, DEFAULT_SIZE
from domain.sheets.references import column_letters
from domain.sheets.styles import Font
from services.printing.pdf_canvas import PdfCanvas

# Lo que un pie deja bajo su última línea.
_BELOW = 7
# Sin alinear con los márgenes de la hoja, Excel usa estos, en pulgadas.
_OWN_MARGIN = 0.75


class HeaderPainter:
    def __init__(
        self, canvas: PdfCanvas, texts: TextPainter, setup: PageSetup, normal: Font, scale: int
    ) -> None:
        self._canvas, self._texts, self._setup, self._normal = canvas, texts, setup, normal
        self._scale = scale if setup.header_footer.scales else FULL_SCALE

    def paint(self, position: int, facts: PageFacts) -> None:
        """position es la de la página en su hoja, desde 0."""
        header, footer = texts_of(self._setup.header_footer, position, facts.number)
        margins, height = self._setup.margins, paper_dots(self._setup)[1]
        for text, is_footer in ((header, False), (footer, True)):
            parts = header_parts(text, facts)
            for side, lines in (
                ("left", parts.left), ("center", parts.center), ("right", parts.right)
            ):  # fmt: skip
                if lines:
                    found = [self._line(line) for line in lines]
                    # Una línea sola se aparta del margen; varias, no.
                    gap = INSET if len(found) == 1 else 0
                    pitch = scaled(GRID, self._scale)
                    total = sum(line.ascent + line.descent + pitch for line in found) - pitch
                    if is_footer:
                        top = height - dots(margins.footer) - gap - total
                        top -= scaled(_BELOW, self._scale)
                    else:
                        top = dots(margins.header) + gap
                    self._paint_lines(found, side, top, pitch, gap)

    def _paint_lines(
        self, lines: list[TextLine], side: str, top: float, pitch: int, gap: int
    ) -> None:
        width, _ = paper_dots(self._setup)
        margins, aligns = self._setup.margins, self._setup.header_footer.aligns
        first = dots(margins.left if aligns else _OWN_MARGIN)
        last = width - dots(margins.right if aligns else _OWN_MARGIN)
        for line in lines:
            left = {
                "left": first + gap,
                "center": (first + last - line.width) / 2,
                "right": last - gap - line.width,
            }[side]
            self._texts.paint_line(line, left, top + line.ascent)
            top += line.ascent + line.descent + pitch

    def _line(self, runs: tuple[HeaderRun, ...]) -> TextLine:
        ruler, normal = self._canvas.fonts, self._letter(HeaderFont())
        pieces = [
            Piece(
                run.text, self._letter(run.font), f"#{run.font.color}" if run.font.color else INK,
                run.font.underline, run.font.strike, run.font.script,
            )
            for run in runs
        ]  # fmt: skip
        return lines_of(pieces, ruler, None, normal)[0]

    def _letter(self, font: HeaderFont) -> Letter:
        normal = self._normal
        points = font.size or normal.size or DEFAULT_SIZE
        size = max(scaled(letter_dots(points), self._scale), 1)
        family = font.name or normal.name or DEFAULT_FAMILY
        return Letter(family, size, font.bold, font.italic)


def paint_headings(
    canvas: PdfCanvas, panes: list[Pane], normal: Letter, heads: tuple[int, int], share: float
) -> None:
    """Los números de fila y las letras de columna, en una franja antes de las celdas."""
    width, height = heads
    corner = panes[0].box(panes[0].area)
    left, top, thin = corner.left - width, corner.top - height, THIN * share

    def label(text: str, box: Box) -> None:
        middle = (box.height - GRID * share - ruler.ascent(normal) - ruler.descent(normal)) / 2
        x = box.left + (box.width - ruler.width(text, normal)) / 2
        canvas.text(text, x, box.top + middle + ruler.ascent(normal), normal, INK)

    ruler = canvas.fonts
    for pane in panes:
        if pane.columns[0] == panes[0].columns[0]:
            for row in pane.rows:
                y, size = pane.row_axis.start(row), pane.row_axis.size(row)
                label(str(row), Box(left, y, width, size))
                canvas.fill(Box(left, y + size - thin, width, thin), INK)
        if pane.rows[0] == panes[0].rows[0]:
            for column in pane.columns:
                x, size = pane.column_axis.start(column), pane.column_axis.size(column)
                label(column_letters(column), Box(x, top, size, height))
                canvas.fill(Box(x + size - thin, top, thin, height), INK)
    last = panes[-1].box(panes[-1].area)
    canvas.fill(Box(left, corner.top - thin, last.right - left, thin), INK)
    canvas.fill(Box(corner.left - thin, top, thin, last.bottom - top), INK)
    # El marco de alrededor empieza una línea antes de las franjas.
    frame = Box(left, top, last.right - left, last.bottom - top).grown(left=thin, top=thin)
    canvas.fill(Box(frame.left, frame.top, frame.width, thin), INK)
    canvas.fill(Box(frame.left, frame.bottom - thin, frame.width, thin), INK)
    canvas.fill(Box(frame.left, frame.top, thin, frame.height), INK)
    canvas.fill(Box(frame.right - thin, frame.top, thin, frame.height), INK)
