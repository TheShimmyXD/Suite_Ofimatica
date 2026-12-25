"""
El estilo con que nace un gráfico: pocas líneas, un color para lo que importa y el resto en gris,
el título a la izquierda y el nombre de cada línea junto a ella en vez de una leyenda.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from domain.charts.chart import (
    Chart,
    ChartAxis,
    ChartKind,
    Grouping,
    LegendPlace,
    Letters,
    PlotGroup,
    PointLook,
    Series,
    Source,
    ValueLabels,
)
from domain.sheets.drawings import Frame, Outline

ACCENT = "#00709e"
# Para cuando los grises no alcanzan. Su orden importa: cada color se distingue de los vecinos
# también con daltonismo, y todos tienen contraste de 3 a 1 sobre blanco.
PALETTE = (ACCENT, "#c97a10", "#4c9f70", "#b0476b", "#5f7fd0", "#a8642a")
_GRAYS = ("#7f8a91", "#a9b2b7", "#cdd3d6")
_REST = "#cdd3d6"
_PAPER, _TITLE_INK, _TEXT_INK, _GRID = "#ffffff", "#22292d", "#5a656b", "#e3e7e9"
_POINT = 96 / 72
_TITLE_SIZE, _TEXT_SIZE = 14 * _POINT, 9 * _POINT
_LINE, _SOFT_LINE = 2.25 * _POINT, 1.75 * _POINT
_TEXT = Letters(_TEXT_SIZE, _TEXT_INK)
_GRID_LINE = Outline(1.0, _GRID)
_BASE_LINE = Outline(1.0, "#98a2a8")
_TITLE_CORNER = (0.02, 0.025)


@dataclass(frozen=True, slots=True)
class Column:
    """Una serie antes de vestirla: de dónde salen su nombre y sus valores."""

    name: Source | None
    values: Source


def editorial(
    kind: ChartKind,
    columns: Sequence[Column],
    categories: Source | None,
    title: str,
    grouping: Grouping = Grouping.SIDE,
) -> Chart:
    """Un gráfico nuevo con esos datos. Su parte la pone quien lo guarda."""
    if kind.is_round:
        return _round(kind, columns[0], categories, title)
    colors = series_colors(len(columns))
    series = tuple(
        _dressed(kind, column, categories, color, place)
        for place, (column, color) in enumerate(zip(columns, colors, strict=True))
    )
    named = kind is ChartKind.LINE and 1 < len(series) <= len(_GRAYS) + 1
    if named:
        series = tuple(_named_at_end(one) for one in series)
    many = grouping is not Grouping.SIDE
    group = PlotGroup(kind, grouping, series)
    if kind in (ChartKind.COLUMN, ChartKind.BAR):
        group = replace(group, gap=0.6, overlap=1.0 if many else -0.05)
    legend = LegendPlace.TOP if len(series) > 1 and not named else None
    return Chart(
        part="",
        groups=(group,),
        title=title,
        title_letters=Letters(_TITLE_SIZE, _TITLE_INK, bold=True),
        title_corner=_TITLE_CORNER,
        legend=legend,
        legend_letters=_TEXT if legend is not None else None,
        # Acostadas, la primera categoría va arriba, como en la tabla.
        category_axis=ChartAxis(letters=_TEXT, line=_BASE_LINE, is_reversed=kind is ChartKind.BAR),
        value_axis=ChartAxis(letters=_TEXT, grid=_GRID_LINE),
        # A la derecha queda sitio para los nombres de las líneas.
        plot=Frame(0.1, 0.18, 0.72, 0.68) if named else None,
        fill=_PAPER,
    )


def series_colors(count: int) -> list[str]:
    """El acento y grises; si hacen falta más, la paleta, y lo que pase de ella, en gris."""
    if count <= len(_GRAYS) + 1:
        return [ACCENT, *_GRAYS][:count]
    return [PALETTE[place] if place < len(PALETTE) else _REST for place in range(count)]


def _dressed(
    kind: ChartKind, column: Column, categories: Source | None, color: str, place: int
) -> Series:
    plain = Series(values=column.values, categories=categories, name=column.name)
    if kind is ChartKind.LINE:
        return replace(plain, outline=Outline(_LINE if place == 0 else _SOFT_LINE, color))
    return replace(plain, fill=color)


def _named_at_end(series: Series) -> Series:
    """Con su nombre a la derecha del último punto que tiene un número."""
    last = max(
        (i for i, value in enumerate(series.values.saved) if isinstance(value, float | int)),
        default=0,
    )
    color = series.outline.color if series.outline is not None else _TEXT_INK
    ink = color if color == ACCENT else _TEXT_INK
    letters = Letters(_TEXT_SIZE, ink, bold=color == ACCENT)
    label = ValueLabels(shows_value=False, shows_series=True, place="r", letters=letters)
    return replace(series, point_labels=((last, label),))


def _round(kind: ChartKind, column: Column, categories: Source | None, title: str) -> Chart:
    is_ring = kind is ChartKind.DOUGHNUT
    gap = Outline(1.5 * _POINT, _PAPER)
    colors = series_colors(len(column.values.saved))
    series = Series(
        values=column.values,
        categories=categories,
        name=column.name,
        points=tuple(PointLook(place, color, gap) for place, color in enumerate(colors)),
        labels=ValueLabels(
            shows_value=False,
            shows_percent=True,
            shows_category=kind is ChartKind.PIE,
            place="outEnd" if kind is ChartKind.PIE else "",
            code="0%",
            letters=Letters(_TEXT_SIZE, _PAPER, bold=True) if is_ring else _TEXT,
        ),
    )
    return Chart(
        part="",
        groups=(PlotGroup(kind, Grouping.SIDE, (series,), hole=0.62 if is_ring else 0.0),),
        title=title,
        title_letters=Letters(_TITLE_SIZE, _TITLE_INK, bold=True),
        title_corner=_TITLE_CORNER,
        legend=LegendPlace.RIGHT if is_ring else None,
        legend_letters=_TEXT if is_ring else None,
        fill=_PAPER,
    )
