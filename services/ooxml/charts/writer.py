"""Escribe un gráfico nativo: su parte (xl/charts/chartN.xml) y su ancla en el dibujo de la hoja."""

from __future__ import annotations

from collections.abc import Iterable
from xml.sax.saxutils import escape, quoteattr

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
from services.ooxml.xml_names import DOC_REL, EMU_PER_PIXEL

_NAMES = (
    'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    f'xmlns:r="{DOC_REL}"'
)
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_TAGS = {
    ChartKind.COLUMN: "barChart",
    ChartKind.BAR: "barChart",
    ChartKind.LINE: "lineChart",
    ChartKind.AREA: "areaChart",
    ChartKind.PIE: "pieChart",
    ChartKind.DOUGHNUT: "doughnutChart",
}
_GROUPINGS = {Grouping.STACKED: "stacked", Grouping.PERCENT: "percentStacked"}
_PLACES = {
    LegendPlace.RIGHT: "r",
    LegendPlace.LEFT: "l",
    LegendPlace.TOP: "t",
    LegendPlace.BOTTOM: "b",
    LegendPlace.CORNER: "tr",
}
_POINT = 96 / 72
_CATEGORY_AXIS, _VALUE_AXIS = 111111101, 111111102


def chart_xml(chart: Chart) -> bytes:
    """La parte entera, con sus etiquetas en el orden que pide la norma (ECMA-376, 21.2)."""
    has_axes = any(not group.kind.is_round for group in chart.groups)
    title = _title(chart.title, chart.title_letters, chart.title_corner) if chart.title else ""
    legend = ""
    if chart.legend is not None:
        legend = (
            f"<c:legend>{_val('legendPos', _PLACES[chart.legend])}{_val('overlay', 0)}"
            f"{_text_look(chart.legend_letters)}</c:legend>"
        )
    body = "".join(_group(group) for group in chart.groups)
    # El orden de las series es único en todo el gráfico, también entre tipos combinados.
    axes = _axes(chart) if has_axes else ""
    return (
        f"{_HEAD}<c:chartSpace {_NAMES}>{_val('roundedCorners', 0)}<c:chart>{title}"
        f"{_val('autoTitleDeleted', int(not chart.titles_itself))}"
        f"<c:plotArea>{_plot(chart.plot)}{body}{axes}</c:plotArea>{legend}"
        f"{_val('plotVisOnly', 1)}{_val('dispBlanksAs', 'gap')}</c:chart>"
        f"{_look(chart.fill, chart.outline, says_none=True)}</c:chartSpace>"
    ).encode()


def _plot(frame: Frame | None) -> str:
    if frame is None:
        return "<c:layout/>"
    sides = zip("xywh", (frame.left, frame.top, frame.width, frame.height), strict=True)
    place = "".join(_val(name, round(size, 5)) for name, size in sides)
    edges = _val("layoutTarget", "inner") + _val("xMode", "edge") + _val("yMode", "edge")
    return f"<c:layout><c:manualLayout>{edges}{place}</c:manualLayout></c:layout>"


def _val(name: str, value: object) -> str:
    return f"<c:{name} val={quoteattr(str(value))}/>"


def _group(group: PlotGroup) -> str:
    kind, tag = group.kind, _TAGS[group.kind]
    parts = []
    if tag == "barChart":
        parts.append(_val("barDir", "bar" if kind is ChartKind.BAR else "col"))
    if not kind.is_round:
        plain = "clustered" if tag == "barChart" else "standard"
        parts.append(_val("grouping", _GROUPINGS.get(group.grouping, plain)))
    parts.append(_val("varyColors", int(kind.is_round)))
    parts += [_series(series, place, kind) for place, series in enumerate(group.series)]
    if tag == "barChart":
        parts.append(_val("gapWidth", round(group.gap * 100)))
        if group.overlap:
            parts.append(_val("overlap", round(group.overlap * 100)))
    if kind is ChartKind.LINE:
        parts.append(_val("marker", 1))
    if kind.is_round:
        parts.append(_val("firstSliceAng", round(group.start_degrees)))
    if kind is ChartKind.DOUGHNUT:
        parts.append(_val("holeSize", round(group.hole * 100)))
    if not kind.is_round:
        parts += [_val("axId", _CATEGORY_AXIS), _val("axId", _VALUE_AXIS)]
    return f"<c:{tag}>{''.join(parts)}</c:{tag}>"


def _series(series: Series, place: int, kind: ChartKind) -> str:
    parts = [_val("idx", place), _val("order", place)]
    if series.name is not None:
        parts.append(f"<c:tx>{_words(series.name)}</c:tx>")
    parts.append(_look(series.fill, series.outline))
    if kind in (ChartKind.COLUMN, ChartKind.BAR):
        parts.append(_val("invertIfNegative", 0))
    if kind is ChartKind.LINE:
        parts.append(_marker(series))
    parts += [_point(point, kind) for point in series.points]
    parts.append(_labels(series.labels, series.point_labels))
    if series.categories is not None:
        parts.append(f"<c:cat>{_data(series.categories)}</c:cat>")
    parts.append(f"<c:val>{_data(series.values, is_number=True)}</c:val>")
    if kind is ChartKind.LINE:
        parts.append(_val("smooth", int(series.smooth)))
    return f"<c:ser>{''.join(parts)}</c:ser>"


def _marker(series: Series) -> str:
    if not series.marker:
        return f"<c:marker>{_val('symbol', 'none')}</c:marker>"
    color = series.outline.color if series.outline is not None else series.fill
    size = min(max(round(series.marker / _POINT), 2), 72)
    look = _look(color, None)
    return f"<c:marker>{_val('symbol', 'circle')}{_val('size', size)}{look}</c:marker>"


def _point(point: PointLook, kind: ChartKind) -> str:
    parts = [_val("idx", point.index)]
    if kind in (ChartKind.COLUMN, ChartKind.BAR):
        parts.append(_val("invertIfNegative", 0))
    parts.append(_val("bubble3D", 0))
    if point.pulled:
        parts.append(_val("explosion", round(point.pulled * 100)))
    return f"<c:dPt>{''.join(parts)}{_look(point.fill, point.outline)}</c:dPt>"


def _labels(labels: ValueLabels | None, singles: Iterable[tuple[int, ValueLabels]]) -> str:
    each = "".join(f"<c:dLbl>{_val('idx', index)}{_label(own)}</c:dLbl>" for index, own in singles)
    if labels is None and not each:
        return ""
    return f"<c:dLbls>{each}{_label(labels or ValueLabels(shows_value=False))}</c:dLbls>"


def _label(labels: ValueLabels) -> str:
    code = (
        f'<c:numFmt formatCode={quoteattr(labels.code)} sourceLinked="0"/>' if labels.code else ""
    )
    shown = (
        ("showLegendKey", False),
        ("showVal", labels.shows_value),
        ("showCatName", labels.shows_category),
        ("showSerName", labels.shows_series),
        ("showPercent", labels.shows_percent),
        ("showBubbleSize", False),
    )
    return (
        f"{code}<c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>{_text_look(labels.letters)}"
        + (_val("dLblPos", labels.place) if labels.place else "")
        + "".join(_val(name, int(is_shown)) for name, is_shown in shown)
    )


def _words(source: Source) -> str:
    if source.formula:
        return _data(source)
    return f"<c:v>{escape(str(source.saved[0]) if source.saved else '')}</c:v>"


def _data(source: Source, is_number: bool = False) -> str:
    """El rango con lo que vale ahora: Excel lo muestra sin tener que recalcular."""
    is_number = is_number or (
        bool(source.saved) and all(isinstance(item, float | None) for item in source.saved)
    )
    kind = "num" if is_number else "str"
    points = "".join(
        f'<c:pt idx="{place}"><c:v>{escape(_written(value))}</c:v></c:pt>'
        for place, value in enumerate(source.saved)
        if value is not None
    )
    code = f"<c:formatCode>{escape(source.code)}</c:formatCode>" if is_number else ""
    inside = f"{code}{_val('ptCount', len(source.saved))}{points}"
    if not source.formula:
        return f"<c:{kind}Lit>{inside}</c:{kind}Lit>"
    return (
        f"<c:{kind}Ref><c:f>{escape(source.formula)}</c:f>"
        f"<c:{kind}Cache>{inside}</c:{kind}Cache></c:{kind}Ref>"
    )


def _written(value: float | str) -> str:
    return value if isinstance(value, str) else repr(value).removesuffix(".0")


def _axes(chart: Chart) -> str:
    lies = any(group.kind is ChartKind.BAR for group in chart.groups)
    between = any(group.kind is not ChartKind.AREA for group in chart.groups)
    across, up = ("l", "b") if lies else ("b", "l")
    first = _axis(chart.category_axis, _CATEGORY_AXIS, _VALUE_AXIS, across)
    # Con las categorías al revés, los números se irían al otro lado del gráfico.
    crossing = "max" if chart.category_axis.is_reversed else "autoZero"
    second = _axis(chart.value_axis, _VALUE_AXIS, _CATEGORY_AXIS, up, crossing)
    tail = f"{_val('auto', 1)}{_val('lblAlgn', 'ctr')}{_val('lblOffset', 100)}{_val('noMultiLvlLbl', 0)}"
    step = chart.value_axis.step
    unit = _val("majorUnit", _written(step)) if step is not None else ""
    sides = _val("crossBetween", "between" if between else "midCat")
    return f"<c:catAx>{first}{tail}</c:catAx><c:valAx>{second}{sides}{unit}</c:valAx>"


def _axis(axis: ChartAxis, own: int, other: int, place: str, crossing: str = "autoZero") -> str:
    ends = "".join(
        _val(name, _written(value))
        for name, value in (("max", axis.high), ("min", axis.low))
        if value is not None
    )
    way = _val("orientation", "maxMin" if axis.is_reversed else "minMax")
    code = quoteattr(axis.code or "General")
    # low las deja en el borde aunque haya negativos; en un eje cruzado al final, sería el otro.
    labels = "nextTo" if crossing == "max" else "low"
    grid = f"<c:majorGridlines>{_look(None, axis.grid)}</c:majorGridlines>" if axis.grid else ""
    return (
        f"{_val('axId', own)}<c:scaling>{way}{ends}</c:scaling>"
        f"{_val('delete', int(not axis.is_shown))}{_val('axPos', place)}{grid}"
        f"{_title(axis.title, axis.letters, None) if axis.title else ''}"
        f'<c:numFmt formatCode={code} sourceLinked="{int(not axis.code)}"/>'
        f"{_val('majorTickMark', 'none')}{_val('minorTickMark', 'none')}{_val('tickLblPos', labels)}"
        f"{_look(None, axis.line, says_none=True)}{_text_look(axis.letters)}"
        f"{_val('crossAx', other)}{_val('crosses', crossing)}"
    )


def _title(text: str, letters: Letters | None, corner: tuple[float, float] | None) -> str:
    look = _run_look("a:rPr", letters)
    lines = "".join(
        f"<a:p><a:r>{look}<a:t>{escape(line)}</a:t></a:r></a:p>" for line in text.split("\n")
    )
    place = ""
    if corner is not None:
        edges = _val("xMode", "edge") + _val("yMode", "edge")
        spot = _val("x", round(corner[0], 5)) + _val("y", round(corner[1], 5))
        place = f"<c:layout><c:manualLayout>{edges}{spot}</c:manualLayout></c:layout>"
    return (
        f"<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/>{lines}</c:rich></c:tx>"
        f"{place}{_val('overlay', 0)}</c:title>"
    )


def _text_look(letters: Letters | None) -> str:
    if letters is None:
        return ""
    look = _run_look("a:defRPr", letters)
    return (
        f"<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr>{look}</a:pPr>"
        '<a:endParaRPr lang="es-ES"/></a:p></c:txPr>'
    )


def _run_look(tag: str, letters: Letters | None) -> str:
    if letters is None:
        return f'<{tag} lang="es-ES"/>' if tag == "a:rPr" else f"<{tag}/>"
    size, flags = (
        round(letters.size / _POINT * 100),
        f'b="{int(letters.bold)}" i="{int(letters.italic)}"',
    )
    # Sin letra propia, la de los textos del tema: a un título Excel le pondría la de los títulos.
    font = f"<a:latin typeface={quoteattr(letters.family or '+mn-lt')}/>"
    return f'<{tag} sz="{size}" {flags}>{_solid(letters.color)}{font}</{tag}>'


def _solid(color: str) -> str:
    return f'<a:solidFill><a:srgbClr val="{color.lstrip("#").upper()}"/></a:solidFill>'


def _look(fill: str | None, outline: Outline | None, says_none: bool = False) -> str:
    """El relleno y la línea. Con says_none, lo que falta se escribe como ninguno."""
    nothing = "<a:noFill/>" if says_none else ""
    inside = _solid(fill) if fill is not None else nothing
    if outline is not None:
        width = round(outline.width * EMU_PER_PIXEL)
        inside += f'<a:ln w="{width}" cap="rnd">{_solid(outline.color)}<a:round/></a:ln>'
    elif says_none:
        inside += "<a:ln><a:noFill/></a:ln>"
    return f"<c:spPr>{inside}</c:spPr>" if inside else ""
