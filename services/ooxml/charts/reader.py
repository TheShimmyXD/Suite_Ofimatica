"""Lee un gráfico (xl/charts/chartN.xml, ECMA-376 parte 1, 21.2)."""

from __future__ import annotations

from collections.abc import Iterator
from xml.etree.ElementTree import Element

from domain.charts.chart import (
    Chart,
    ChartAxis,
    ChartKind,
    Grouping,
    LegendPlace,
    PlotGroup,
    PointLook,
    Series,
    Source,
    ValueLabels,
)
from domain.sheets.drawings import Frame
from services.ooxml.charts.looks import read_letters, read_line, read_solid, words_of
from services.ooxml.package import Package
from services.ooxml.relations import parse_part
from services.ooxml.theme_reader import Theme
from services.ooxml.xml_names import is_true

C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
_KINDS = {
    "lineChart": ChartKind.LINE,
    "areaChart": ChartKind.AREA,
    "pieChart": ChartKind.PIE,
    "doughnutChart": ChartKind.DOUGHNUT,
}
_GROUPINGS = {"stacked": Grouping.STACKED, "percentStacked": Grouping.PERCENT}
_PLACES = {
    "r": LegendPlace.RIGHT,
    "l": LegendPlace.LEFT,
    "t": LegendPlace.TOP,
    "b": LegendPlace.BOTTOM,
    "tr": LegendPlace.CORNER,
}
_POINT = 96 / 72
# Los valores de fábrica de la norma, para lo que el archivo no dice.
_GAP, _HOLE, _MARKER = 150, 10, 5


def read_chart(package: Package, part: str, theme: Theme) -> Chart:
    """El gráfico de una parte. Los tipos que la suite no dibuja quedan en unknown."""
    space = parse_part(package, part)
    chart = space.find(f"{C}chart")
    plot = chart.find(f"{C}plotArea") if chart is not None else None
    if chart is None or plot is None:
        return Chart(part, (), unknown=("",))
    drawn = [item for item in plot if item.tag.endswith("Chart")]
    groups = tuple(group for item in drawn if (group := _group(item, theme)) is not None)
    unknown = tuple(_local(item) for item in drawn if _kind(item) is None)
    title, legend = chart.find(f"{C}title"), chart.find(f"{C}legend")
    frame = space.find(f"{C}spPr")
    categories = next(
        (a for name in ("catAx", "dateAx") for a in plot.iterfind(f"{C}{name}")), None
    )
    return Chart(
        part=part,
        groups=groups,
        title=words_of(title),
        titles_itself=not is_true(_value(chart, "autoTitleDeleted"), default=False),
        title_letters=read_letters(title, theme),
        title_corner=_corner(title),
        legend=_PLACES.get(_value(legend, "legendPos") or "r") if legend is not None else None,
        legend_letters=read_letters(legend, theme),
        category_axis=_axis(categories, theme),
        value_axis=_axis(plot.find(f"{C}valAx"), theme),
        plot=_plot(plot),
        fill=read_solid(frame, theme),
        outline=read_line(frame, theme),
        unknown=unknown,
    )


def _kind(item: Element) -> ChartKind | None:
    name = _local(item)
    if name == "barChart":
        return ChartKind.BAR if _value(item, "barDir") == "bar" else ChartKind.COLUMN
    return _KINDS.get(name)


def _group(item: Element, theme: Theme) -> PlotGroup | None:
    kind = _kind(item)
    if kind is None:
        return None
    shared = item.find(f"{C}dLbls")
    series = sorted(item.iterfind(f"{C}ser"), key=lambda one: _whole(one, "order", 0))
    return PlotGroup(
        kind=kind,
        grouping=_GROUPINGS.get(_value(item, "grouping") or "", Grouping.SIDE),
        series=tuple(_series(one, kind, shared, theme) for one in series),
        gap=_whole(item, "gapWidth", _GAP) / 100,
        overlap=_whole(item, "overlap", 0) / 100,
        hole=_whole(item, "holeSize", _HOLE) / 100 if kind is ChartKind.DOUGHNUT else 0.0,
        start_degrees=float(_whole(item, "firstSliceAng", 0)),
    )


def _series(item: Element, kind: ChartKind, shared: Element | None, theme: Theme) -> Series:
    look, own = item.find(f"{C}spPr"), item.find(f"{C}dLbls")
    labels = own if own is not None else shared
    return Series(
        values=_source(item.find(f"{C}val")) or Source(),
        categories=_source(item.find(f"{C}cat")),
        name=_source(item.find(f"{C}tx")),
        fill=read_solid(look, theme),
        outline=read_line(look, theme),
        points=tuple(_point(one, theme) for one in item.iterfind(f"{C}dPt")),
        labels=_labels(labels, theme) if labels is not None else None,
        point_labels=_point_labels(labels, theme),
        smooth=kind is ChartKind.LINE and _flag(item, "smooth"),
        marker=_marker(item) if kind is ChartKind.LINE else 0.0,
    )


def _source(item: Element | None) -> Source | None:
    """Un rango con lo que guardó, o los datos escritos en el propio gráfico."""
    if item is None:
        return None
    if (literal := item.findtext(f"{C}v")) is not None:
        return Source(saved=(literal,))
    holder = next(iter(item), None)
    if holder is None:
        return None
    cache = next(
        (
            one
            for one in holder.iter()
            if _local(one) in ("numCache", "strCache", "numLit", "strLit")
        ),
        None,
    )
    # Con varios niveles, Excel escribe primero el de más adentro.
    level = holder.find(f".//{C}lvl")
    points = level if level is not None else cache
    is_number = cache is not None and _local(cache).startswith("num")
    count = _whole(cache, "ptCount", 0) if cache is not None else 0
    if cache is None and level is not None:
        count = _whole(holder.find(f"{C}multiLvlStrCache"), "ptCount", 0)
    saved: list[float | str | None] = [None] * count
    for place, text in _points(points):
        if place < count:
            saved[place] = _number(text) if is_number else text
    code = cache.findtext(f"{C}formatCode") if cache is not None else None
    return Source(holder.findtext(f"{C}f") or "", tuple(saved), code or "General")


def _points(cache: Element | None) -> Iterator[tuple[int, str]]:
    for item in cache.iterfind(f"{C}pt") if cache is not None else ():
        yield int(item.get("idx", "0")), item.findtext(f"{C}v") or ""


def _number(text: str) -> float | str:
    """Un error (#N/A) queda guardado como texto entre los números."""
    try:
        return float(text)
    except ValueError:
        return text


def _point(item: Element, theme: Theme) -> PointLook:
    look = item.find(f"{C}spPr")
    pulled = _whole(item, "explosion", 0) / 100
    return PointLook(
        _whole(item, "idx", 0), read_solid(look, theme), read_line(look, theme), pulled
    )


def _labels(item: Element, theme: Theme) -> ValueLabels | None:
    shown = [_flag(item, name) for name in ("showVal", "showCatName", "showSerName", "showPercent")]
    if _flag(item, "delete", False) or not any(shown):
        return None
    form = item.find(f"{C}numFmt")
    linked = form is None or is_true(form.get("sourceLinked"))
    return ValueLabels(
        *shown,
        place=_value(item, "dLblPos") or "",
        code="" if linked else form.get("formatCode", ""),
        letters=read_letters(item, theme),
    )


def _point_labels(item: Element | None, theme: Theme) -> tuple[tuple[int, ValueLabels], ...]:
    found = item.iterfind(f"{C}dLbl") if item is not None else ()
    pairs = ((_whole(one, "idx", 0), _labels(one, theme)) for one in found)
    return tuple((index, labels) for index, labels in pairs if labels is not None)


def _corner(title: Element | None) -> tuple[float, float] | None:
    """La esquina de un título movido a mano."""
    place = title.find(f"{C}layout/{C}manualLayout") if title is not None else None
    left, top = _real(place, "x"), _real(place, "y")
    return None if left is None or top is None else (left, top)


def _plot(area: Element) -> Frame | None:
    """El sitio de los datos si se puso a mano. Solo el de adentro, sin las etiquetas."""
    place = area.find(f"{C}layout/{C}manualLayout")
    sides = [_real(place, name) for name in "xywh"]
    if _value(place, "layoutTarget") != "inner" or None in sides:
        return None
    return Frame(*sides)


def _marker(item: Element) -> float:
    marker = item.find(f"{C}marker")
    if marker is None or _value(marker, "symbol") == "none":
        return 0.0
    return _whole(marker, "size", _MARKER) * _POINT


def _axis(item: Element | None, theme: Theme) -> ChartAxis:
    if item is None:
        return ChartAxis()
    scale, form = item.find(f"{C}scaling"), item.find(f"{C}numFmt")
    grid = item.find(f"{C}majorGridlines")
    linked = form is None or is_true(form.get("sourceLinked"))
    return ChartAxis(
        low=_real(scale, "min"),
        high=_real(scale, "max"),
        step=_real(item, "majorUnit"),
        is_shown=not _flag(item, "delete", False),
        is_reversed=_value(scale, "orientation") == "maxMin",
        code="" if linked else form.get("formatCode", ""),
        title=words_of(item.find(f"{C}title")),
        letters=read_letters(item, theme),
        line=read_line(item.find(f"{C}spPr"), theme),
        grid=read_line(grid.find(f"{C}spPr"), theme, default=True) if grid is not None else None,
    )


def _local(item: Element) -> str:
    return item.tag.rpartition("}")[2]


def _value(parent: Element | None, name: str) -> str | None:
    item = parent.find(f"{C}{name}") if parent is not None else None
    return item.get("val") if item is not None else None


def _flag(parent: Element, name: str, default: bool = False) -> bool:
    """Un sí o no. La etiqueta sin val es un sí (CT_Boolean); sin etiqueta, default."""
    item = parent.find(f"{C}{name}")
    return default if item is None else is_true(item.get("val"), default=True)


def _whole(parent: Element | None, name: str, default: int) -> int:
    text = _value(parent, name)
    return default if text is None else int(text.rstrip("%"))


def _real(parent: Element | None, name: str) -> float | None:
    text = _value(parent, name)
    return None if text is None else float(text)
