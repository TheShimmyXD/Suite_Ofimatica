"""Los estilos del libro como los pinta la ventana: colores en #rrggbb y medidas en píxeles."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from domain.conditional.bars import BarSpan, DataBar
from domain.formats.gallery import format_name
from domain.sheets.cell_text import format_code
from domain.sheets.cells import TextRun
from domain.sheets.colors import Palette, mix
from domain.sheets.display import indent_pixels
from domain.sheets.fonts import DEFAULT_FAMILY, DEFAULT_SIZE, FontMeasure, measure
from domain.sheets.styles import CellStyle, Fill, Font, Side
from domain.sheets.workbook import WorkbookInfo

_PIXELS_PER_POINT = 96 / 72
_BLACK, _WHITE = "#000000", "#ffffff"
# Qué parte de la celda cubre la trama con su primer color (ECMA-376, parte 1, 18.18.55). La
# trama se pinta como un color liso con esa mezcla.
_COVERAGE = {
    "solid": 1.0,
    "darkGray": 0.75,
    "mediumGray": 0.5,
    "lightGray": 0.25,
    "gray125": 0.125,
    "gray0625": 0.0625,
    **dict.fromkeys(
        ("darkHorizontal", "darkVertical", "darkDown", "darkUp", "darkGrid", "darkTrellis"), 0.5
    ),
    **dict.fromkeys(
        ("lightHorizontal", "lightVertical", "lightDown", "lightUp", "lightGrid", "lightTrellis"),
        0.25,
    ),
}


@dataclass(frozen=True, slots=True)
class LineView:
    style: str
    color: str


@dataclass(frozen=True, slots=True)
class GradientView:
    """degrees es la dirección, como en el archivo; stops, posición de 0 a 1 y color."""

    degrees: float
    stops: tuple[tuple[float, str], ...]


@dataclass(frozen=True, slots=True)
class StyleView:
    """size es el tamaño de la letra; line, su alto de línea. None: sin color propio o sin nada."""

    family: str
    size: float
    line: int
    bold: bool
    italic: bool
    strike: bool
    underline: str | None
    color: str | None
    fill: str | None
    gradient: GradientView | None
    left: LineView | None
    right: LineView | None
    top: LineView | None
    bottom: LineView | None
    horizontal: str | None
    vertical: str | None
    wrap: bool
    shrink: bool
    indent: int
    # Para los botones: la letra en puntos y el nombre del formato de número.
    points: float
    number_format: str


@dataclass(frozen=True, slots=True)
class RunView:
    """Un tramo de un texto con varios formatos. script es superscript, subscript o None."""

    text: str
    family: str
    size: float
    line: int
    bold: bool
    italic: bool
    strike: bool
    underline: str | None
    color: str | None
    script: str | None


def run_views(runs: Sequence[TextRun], style: CellStyle, palette: Palette) -> list[RunView]:
    """Los tramos como se pintan. Lo que un tramo no dice lo pone la letra de la celda."""
    return [_run(run, style.font, palette) for run in runs]


def _run(run: TextRun, cell: Font, palette: Palette) -> RunView:
    own = run.font or cell
    font = replace(own, name=own.name or cell.name, size=own.size or cell.size)
    return RunView(
        text=run.text,
        family=font.name or DEFAULT_FAMILY,
        size=_points(font) * _PIXELS_PER_POINT,
        line=measure(font).line,
        bold=font.bold,
        italic=font.italic,
        strike=font.strike,
        underline=font.underline,
        color=palette.css(font.color),
        script=run.script,
    )


@dataclass(frozen=True, slots=True)
class BarView:
    """
    La barra de una celda. origin es dónde está el 0 y share cuánto ocupa de su lado, de 0 a 1;
    con right_to_left, todo se cuenta desde la derecha. axis es el color de la línea del 0.
    """

    origin: float
    share: float
    backwards: bool
    color: str
    gradient: bool
    border: str | None
    axis: str | None
    right_to_left: bool


def bar_view(bar: DataBar, span: BarSpan, palette: Palette) -> BarView:
    color = (span.is_negative and bar.negative) or bar.color
    border = bar.negative_border if span.is_negative else bar.border
    return BarView(
        origin=span.origin,
        share=span.share,
        backwards=span.backwards,
        color=palette.css(color) or _BLACK,
        gradient=bar.gradient,
        border=palette.css(border),
        axis=(palette.css(bar.axis) or _BLACK) if span.shows_axis else None,
        right_to_left=bar.right_to_left,
    )


def style_views(info: WorkbookInfo) -> list[StyleView]:
    """Un estilo por cada formato de celda, en el orden del libro."""
    normal = measure(info.normal_font)
    return [style_view(style, info.palette, normal) for style in info.styles]


def style_view(style: CellStyle, palette: Palette, normal: FontMeasure) -> StyleView:
    font, border, alignment = style.font, style.border, style.alignment
    return StyleView(
        family=font.name or DEFAULT_FAMILY,
        size=_points(font) * _PIXELS_PER_POINT,
        line=measure(font).line,
        bold=font.bold,
        italic=font.italic,
        strike=font.strike,
        underline=font.underline,
        color=palette.css(font.color),
        fill=_fill(style.fill, palette),
        gradient=_gradient(style.fill, palette),
        left=_line(border.left, palette),
        right=_line(border.right, palette),
        top=_line(border.top, palette),
        bottom=_line(border.bottom, palette),
        horizontal=alignment.horizontal,
        vertical=alignment.vertical,
        wrap=alignment.wrap,
        shrink=alignment.shrink,
        indent=indent_pixels(style, normal),
        points=_points(font),
        number_format=format_name(format_code(style)),
    )


def _points(font: Font) -> float:
    return DEFAULT_SIZE if font.size is None else font.size


def _fill(fill: Fill, palette: Palette) -> str | None:
    share = _COVERAGE.get(fill.pattern or "none")
    if share is None:
        return None
    front = palette.css(fill.foreground) or _BLACK
    if share == 1:
        return front
    return mix(front, palette.css(fill.background) or _WHITE, share)


def _gradient(fill: Fill, palette: Palette) -> GradientView | None:
    if fill.gradient is None or not fill.gradient.stops:
        return None
    stops = tuple((at, palette.css(color) or _WHITE) for at, color in fill.gradient.stops)
    return GradientView(fill.gradient.degrees, stops)


def _line(side: Side, palette: Palette) -> LineView | None:
    if side.style in (None, "none"):
        return None
    return LineView(side.style, palette.css(side.color) or _BLACK)
