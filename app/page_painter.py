"""Dibuja las celdas de una página en el PDF: rellenos, barras, bordes y textos."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from app.cell_look import BarView, LineView, StyleView
from app.desk_views import CellView
from app.page_text import TextPainter
from domain.printing.axis import Axis
from domain.printing.box import Box
from domain.printing.paging import Page
from domain.printing.text_layout import GRID, is_low
from domain.sheets.cells import Sheet
from domain.sheets.references import Area
from services.printing.pdf_canvas import PdfCanvas

# Al 100 %, en puntos de impresora. Todo borde va centrado un poco antes de la línea de la celda.
EDGE = 4
THIN, MEDIUM, THICK, HAIR = 8, 16, 24, 1
# Grosor y trazo de cada estilo de línea (ECMA-376, parte 1, 18.18.3); el trazo, en grosores finos.
STROKES: dict[str, tuple[int, tuple[int, ...]]] = {
    "hair": (HAIR, ()),
    "dotted": (THIN, (1, 1)),
    "dashed": (THIN, (3, 1)),
    "dashDot": (THIN, (9, 3, 3, 3)),
    "dashDotDot": (THIN, (9, 3, 3, 3, 3, 3)),
    "thin": (THIN, ()),
    "medium": (MEDIUM, ()),
    "mediumDashed": (MEDIUM, (9, 3)),
    "mediumDashDot": (MEDIUM, (9, 3, 3, 3)),
    "mediumDashDotDot": (MEDIUM, (9, 3, 3, 3, 3, 3)),
    "slantDashDot": (MEDIUM, (11, 1, 5, 1)),
    "thick": (THICK, ()),
}
DOUBLE = "double"
# De menos a más: en una línea que comparten dos celdas se ve el que pesa más.
WEIGHTS = {
    style: at
    for at, style in enumerate(
        ("hair", "dotted", "dashDotDot", "dashDot", "dashed", "thin", "mediumDashDotDot",
         "slantDashDot", "mediumDashDot", "mediumDashed", "medium", "thick", DOUBLE)
    )
}  # fmt: skip
BLACK, PAPER = "#000000", "#ffffff"
# Hasta cuántas columnas fuera de la página se busca un texto que entre en ella.
REACH = 30
# De una barra: lo libre a cada lado, y cuánto blanco lleva la punta de un degradado.
_BAR_GAP, _LIGHTEST = 13, 0.9
_HEX_PARTS = (1, 3, 5)


@dataclass(frozen=True, slots=True)
class Pane:
    """Un trozo seguido de la página: el de los títulos o el del contenido."""

    rows: tuple[int, ...]
    columns: tuple[int, ...]
    row_axis: Axis
    column_axis: Axis

    @property
    def area(self) -> Area:
        return Area(self.rows[0], self.columns[0], self.rows[-1], self.columns[-1])

    def box(self, area: Area) -> Box:
        left, top = self.column_axis.start(area.left), self.row_axis.start(area.top)
        return Box(
            left,
            top,
            self.column_axis.start(area.right + 1) - left,
            self.row_axis.start(area.bottom + 1) - top,
        )


def panes_of(
    page: Page, row_size: Callable[[int], int], column_size: Callable[[int], int]
) -> list[Pane]:
    """Hasta cuatro: los títulos de filas y de columnas, lo de los dos y el contenido."""
    title_height = sum(page.rows.sizes[: len(page.rows.repeated)])
    title_width = sum(page.columns.sizes[: len(page.columns.repeated)])
    return [
        Pane(
            rows,
            columns,
            Axis(rows[0], page.top + down, row_size),
            Axis(columns[0], page.left + across, column_size),
        )
        for rows, down in ((page.rows.repeated, 0), (page.rows.numbers, title_height))
        for columns, across in ((page.columns.repeated, 0), (page.columns.numbers, title_width))
        if rows and columns
    ]


@dataclass(frozen=True, slots=True)
class SheetLook:
    """Lo que hace falta de una hoja para pintarla."""

    sheet: Sheet
    styles: Sequence[StyleView]
    cells: Mapping[tuple[int, int], CellView]
    shows_grid: bool
    is_black_and_white: bool

    def style_at(self, row: int, column: int) -> StyleView:
        cell = self.cells.get((row, column))
        if cell is not None:
            return cell.look or self.styles[cell.style]
        return self.styles[self.sheet.style_at(row, column)]

    def is_empty(self, row: int, column: int) -> bool:
        cell = self.sheet.cell(row, column)
        return cell is None or cell.value is None


class PanePainter:
    def __init__(
        self, canvas: PdfCanvas, texts: TextPainter, look: SheetLook, pane: Pane, share: float
    ) -> None:
        """share es la escala de la hoja, de 0 a 1."""
        self._canvas, self._texts, self._look = canvas, texts, look
        self._pane, self._share = pane, share
        self._descents: dict[int, int] = {}
        self._merged = look.sheet.merged_in(pane.area)
        self._covered = {
            (row, column): item
            for item in self._merged
            if (seen := item.meeting(_reaching(pane.area))) is not None
            for row in range(seen.top, seen.bottom + 1)
            for column in range(seen.left, seen.right + 1)
        }

    def paint(self) -> None:
        whole = self._pane.box(self._pane.area)
        # Los bordes de fuera quedan un poco antes de la primera celda.
        around = (EDGE + THICK) * self._share
        with self._canvas.clipped(whole.grown(around, around, THIN, THIN)):
            if self._look.shows_grid:
                self._paint_grid(whole)
            self._paint_fills()
            self._paint_borders()
        with self._canvas.clipped(whole):
            self._paint_texts()

    def _paint_grid(self, whole: Box) -> None:
        shift, pane = EDGE * self._share, self._pane
        for column in (*pane.columns, pane.columns[-1] + 1):
            x = pane.column_axis.start(column) - shift
            self._canvas.fill(Box(x, whole.top - shift, 1, whole.height), BLACK)
        for row in (*pane.rows, pane.rows[-1] + 1):
            y = pane.row_axis.start(row) - shift
            self._canvas.fill(Box(whole.left - shift, y, whole.width, 1), BLACK)

    def _each_cell(self) -> list[tuple[int, int, Area | None]]:
        return [
            (row, column, self._covered.get((row, column)))
            for row in self._pane.rows
            for column in self._pane.columns
        ]

    def _paint_fills(self) -> None:
        for row, column, area in self._each_cell():
            if area is None:
                self._paint_fill(row, column, self._pane.box(Area(row, column, row, column)))
        for area in self._merged:
            box = self._pane.box(area)
            if self._look.shows_grid:
                # Una combinada no deja ver la cuadrícula de dentro.
                shift = EDGE * self._share
                self._canvas.fill(box.grown(shift - 1, shift - 1, -shift, -shift), PAPER)
            self._paint_fill(area.top, area.left, box)

    def _paint_fill(self, row: int, column: int, box: Box) -> None:
        if self._look.is_black_and_white:
            return
        style, shift = self._look.style_at(row, column), EDGE * self._share
        around = box.grown(shift, shift, 1 - shift, 1 - shift)
        if style.gradient is not None:
            self._canvas.shade(around, style.gradient.degrees, style.gradient.stops)
        elif style.fill is not None:
            self._canvas.fill(around, style.fill)
        cell = self._look.cells.get((row, column))
        if cell is not None and cell.bar is not None:
            self._paint_bar(cell.bar, box)

    def _paint_bar(self, bar: BarView, box: Box) -> None:
        gap = _BAR_GAP * self._share
        room = max(box.width - 2 * gap - GRID * self._share, 0)
        zero = room * bar.origin
        length = (zero if bar.backwards else room - zero) * bar.share
        start = zero - length if bar.backwards else zero
        if bar.right_to_left:
            start, zero = room - start - length, room - zero
        body = Box(
            box.left + gap + start, box.top + gap, length, box.height - 3 * gap - GRID * self._share
        )
        if body.width > 0 and body.height > 0:
            if bar.gradient:
                stops = [(0.0, bar.color), (1.0, _lighter(bar.color))]
                goes_right = bar.backwards == bar.right_to_left
                self._canvas.shade(body, 0 if goes_right else 180, stops)
            else:
                self._canvas.fill(body, bar.color)
            if bar.border is not None:
                self._canvas.shape("rect", body, line=(THIN * self._share, bar.border))
        if bar.axis is not None:
            x, thin = box.left + gap + zero, THIN * self._share
            dash = (3 * thin, 2 * thin)
            self._canvas.line((x, box.top), (x, box.bottom - thin), thin, bar.axis, dash)

    def _paint_borders(self) -> None:
        """Cada línea entre dos celdas se dibuja una vez, con el borde de más peso."""
        found: dict[tuple[bool, float, float], tuple[LineView, float]] = {}

        def add(line: LineView | None, is_across: bool, x: float, y: float, length: float) -> None:
            old = found.get((is_across, x, y))
            if line is not None and (old is None or _weight(old[0]) < _weight(line)):
                found[is_across, x, y] = line, length

        for row, column, area in self._each_cell():
            style = self._look.style_at(row, column)
            box = self._pane.box(Area(row, column, row, column))
            # De una combinada solo se ven los bordes de fuera.
            if area is None or area.left == column:
                add(style.left, False, box.left, box.top, box.height)
            if area is None or area.right == column:
                add(style.right, False, box.right, box.top, box.height)
            if area is None or area.top == row:
                add(style.top, True, box.left, box.top, box.width)
            if area is None or area.bottom == row:
                add(style.bottom, True, box.left, box.bottom, box.width)
        # El extremo tapa la esquina con el grosor de una línea fina.
        corner = THIN * self._share
        for (is_across, x, y), (line, length) in found.items():
            for shift, width, color, dash in self._strokes(line):
                if is_across:
                    start, end = (x - corner, y + shift), (x + length, y + shift)
                else:
                    start, end = (x + shift, y - corner), (x + shift, y + length)
                self._canvas.line(start, end, width, color, dash)

    def _strokes(self, line: LineView) -> list[tuple[float, float, str, tuple[float, ...]]]:
        """Cuánto se corre cada trazo, su grosor, su color y sus rayas."""
        color = BLACK if self._look.is_black_and_white else line.color
        thin = THIN * self._share
        if line.style == DOUBLE:
            return [(shift * thin - EDGE * self._share, thin, color, ()) for shift in (-1, 1)]
        width, dash = STROKES.get(line.style, STROKES["thin"])
        size = max(width * self._share, 1)
        return [(-EDGE * self._share, size, color, tuple(one * thin for one in dash))]

    def _paint_texts(self) -> None:
        for row, column, area in self._each_cell():
            if area is None:
                self._paint_text(row, column, None)
        for area in self._merged:
            self._paint_text(area.top, area.left, area)
        first, last = self._pane.columns[0], self._pane.columns[-1]
        for row in self._pane.rows:
            self._paint_incoming(row, range(first, max(first - REACH, 0), -1))
            self._paint_incoming(row, range(last, last + REACH + 1))

    def _paint_text(self, row: int, column: int, merged: Area | None) -> None:
        cell = self._look.cells.get((row, column))
        if cell is None or cell.kind == "empty":
            return
        box = self._pane.box(merged or Area(row, column, row, column))
        style = self._look.style_at(row, column)
        if box.width <= 0 or box.height <= 0:
            return
        if self._look.is_black_and_white:
            style, cell = _in_black(style, cell)

        def free(side: str, wanted: float) -> float:
            # Una combinada no se sale de su sitio.
            return 0 if merged else self._free_space(row, column, side, wanted)

        lowest = 0 if merged else self._lowest(row)
        self._texts.paint(cell, style, box, free, lowest, self._pane.box(self._pane.area))

    def _lowest(self, row: int) -> int:
        """Lo que baja la letra más grande de los textos de la fila que van abajo."""
        if row not in self._descents:
            self._descents[row] = max(
                (
                    self._texts.descent(cell, style)
                    for column in self._look.sheet.rows.get(row, {})
                    if (cell := self._look.cells.get((row, column))) is not None
                    and cell.text
                    and (row, column) not in self._covered
                    and is_low((style := self._look.style_at(row, column)).vertical)
                ),
                default=0,
            )
        return self._descents[row]

    def _paint_incoming(self, row: int, columns: range) -> None:
        """El texto de la celda ocupada más cercana fuera de la página, que puede entrar en ella."""
        for at, column in enumerate(columns):
            if not self._is_free(row, column):
                cell = self._look.cells.get((row, column))
                if at and cell is not None and cell.kind == "text":
                    self._paint_text(row, column, None)
                return

    def _is_free(self, row: int, column: int) -> bool:
        return self._look.is_empty(row, column) and (row, column) not in self._covered

    def _free_space(self, row: int, column: int, side: str, wanted: float) -> float:
        step = -1 if side == "left" else 1
        found, column = 0.0, column + step
        while found < wanted and column >= 1 and self._is_free(row, column):
            found += self._pane.column_axis.size(column)
            column += step
            if abs(column - self._pane.columns[0]) > 4 * REACH + len(self._pane.columns):
                break
        return found


def _reaching(area: Area) -> Area:
    """El área y las columnas de donde puede entrar un texto."""
    return Area(area.top, max(area.left - REACH, 1), area.bottom, area.right + REACH)


def _in_black(style: StyleView, cell: CellView) -> tuple[StyleView, CellView]:
    runs = [replace(run, color=None) for run in cell.runs]
    return replace(style, color=None), replace(cell, color=None, runs=runs)


def _weight(line: LineView) -> int:
    return WEIGHTS.get(line.style, WEIGHTS["thin"])


def _lighter(color: str) -> str:
    """El color con casi todo blanco, para la punta de una barra."""
    parts = (int(color[at : at + 2], 16) for at in _HEX_PARTS)
    return "#" + "".join(f"{round(part + (255 - part) * _LIGHTEST):02x}" for part in parts)
