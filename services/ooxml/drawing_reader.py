"""Lee los dibujos de una hoja (xl/drawings/drawingN.xml): imágenes, formas y grupos."""

from __future__ import annotations

import logging
from xml.etree.ElementTree import Element

from domain.sheets.drawings import Corner, Drawing, Frame, Picture, Shape
from services.ooxml.drawing_colors import (
    degrees,
    percent,
    pixels,
    read_fill,
    read_outline,
)
from services.ooxml.drawing_text import read_text
from services.ooxml.package import Package
from services.ooxml.relations import Relation, parse_part, read_relations
from services.ooxml.theme_reader import DRAW, Theme, read_drawing_theme
from services.ooxml.workbook_reader import workbook_part
from services.ooxml.xml_names import DOC_REL, EMU_PER_PIXEL, is_true

logger = logging.getLogger(__name__)

_XDR = "{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}"
_ROUND = ("ellipse", "flowChartConnector", "flowChartOr", "flowChartSummingJunction")
_LINES = ("line", "straightConnector1")
# El radio de fábrica de roundRect (ECMA-376, presetShapeDefinitions.xml).
_RADIUS = 0.16667
_HALF_TURN = 180


def read_drawings(package: Package, sheet_part: str) -> tuple[Drawing, ...]:
    """Los objetos de la hoja, de atrás hacia adelante. Los ocultos y los gráficos no salen."""
    part = _target(read_relations(package, sheet_part), "drawing")
    if part is None:
        return ()
    reader, found = _DrawingReader(package, part), []
    for item in parse_part(package, part):
        try:
            found.append(reader.anchored(item))
        except ValueError:
            # Un objeto que no se entiende no impide ver la hoja: el archivo lo conserva igual.
            logger.warning("Un dibujo tiene una medida que no se entiende")
    return tuple(item for item in found if item is not None)


class _DrawingReader:
    def __init__(self, package: Package, part: str) -> None:
        self._relations = read_relations(package, part)
        theme = _target(read_relations(package, workbook_part(package)), "theme")
        self._theme = read_drawing_theme(parse_part(package, theme)) if theme else Theme()

    def anchored(self, anchor: Element) -> Drawing | None:
        start, end = anchor.find(f"{_XDR}from"), anchor.find(f"{_XDR}to")
        size, data = anchor.find(f"{_XDR}ext"), anchor.find(f"{_XDR}clientData")
        if start is None or (end is None and size is None):
            # Los controles van en mc:AlternateContent; un ancla absoluta no tiene muestra.
            logger.info("Objeto de dibujo sin soporte: %s", anchor.tag.rpartition("}")[2])
            return None
        shapes = [shape for item in anchor for shape in self._shapes(item, Frame())]
        if not shapes:
            return None
        return Drawing(
            start=_corner(start),
            end=_corner(end) if end is not None else None,
            size=None if end is not None else (pixels(size.get("cx")), pixels(size.get("cy"))),
            shapes=tuple(shapes),
            is_printed=data is None or is_true(data.get("fPrintsWithSheet"), default=True),
        )

    def _shapes(self, item: Element, frame: Frame) -> list[Shape]:
        """Las formas de un objeto. frame es su sitio en el ancla."""
        kind = item.tag.removeprefix(_XDR)
        if kind not in ("sp", "pic", "cxnSp", "grpSp") or _is_hidden(item):
            return []
        if kind == "grpSp":
            return self._group(item, frame)
        properties, style = item.find(f"{_XDR}spPr"), item.find(f"{_XDR}style")
        if properties is None:
            return []
        geometry = properties.find(f"{DRAW}prstGeom")
        name = geometry.get("prst", "rect") if geometry is not None else "rect"
        transform = properties.find(f"{DRAW}xfrm")
        turn = transform.attrib if transform is not None else {}
        paint = read_fill(properties, style, self._theme)
        return [
            Shape(
                kind=_kind(name),
                frame=frame,
                radius=_radius(geometry) if name == "roundRect" else 0.0,
                degrees=degrees(turn.get("rot")),
                flip_across=is_true(turn.get("flipH")),
                flip_down=is_true(turn.get("flipV")),
                fill=paint.color,
                gradient=paint.gradient,
                outline=read_outline(properties, style, self._theme),
                picture=self._picture(item) if kind == "pic" else None,
                text=read_text(item.find(f"{_XDR}txBody"), style, self._theme),
            )
        ]

    def _group(self, group: Element, frame: Frame) -> list[Shape]:
        """Las formas de un grupo. Sus medidas van en las del rectángulo chOff y chExt."""
        transform = group.find(f"{_XDR}grpSpPr/{DRAW}xfrm")
        if transform is None:
            return []
        if transform.get("rot", "0") != "0":
            logger.info("Un grupo girado se ve sin girar")
        origin, extent = transform.find(f"{DRAW}chOff"), transform.find(f"{DRAW}chExt")
        if origin is None or extent is None:
            return []
        left, top = int(origin.get("x", "0")), int(origin.get("y", "0"))
        # Un grupo de una sola línea no tiene ancho o no tiene alto.
        width, height = (max(int(extent.get(name, "0")), 1) for name in ("cx", "cy"))
        shapes = []
        for item in group:
            place = item.find(f"{_XDR}spPr/{DRAW}xfrm")
            if place is None:
                place = item.find(f"{_XDR}grpSpPr/{DRAW}xfrm")
            if place is None:
                continue
            x, y, across, down = _rectangle(place)
            inner = Frame((x - left) / width, (y - top) / height, across / width, down / height)
            shapes += self._shapes(item, frame.inner(inner))
        return shapes

    def _picture(self, item: Element) -> Picture | None:
        blip = item.find(f"{_XDR}blipFill/{DRAW}blip")
        name = blip.get(f"{{{DOC_REL}}}embed") if blip is not None else None
        relation = self._relations.get(name or "")
        if relation is None or relation.external:
            return None
        crop = item.find(f"{_XDR}blipFill/{DRAW}srcRect")
        sides = crop.attrib if crop is not None else {}
        left, top, right, bottom = (percent(sides.get(side)) for side in "ltrb")
        return Picture(relation.target, (left, top, right, bottom))


def _corner(item: Element) -> Corner:
    def number(name: str) -> int:
        return int(item.findtext(f"{_XDR}{name}", "0"))

    down, right = number("rowOff") / EMU_PER_PIXEL, number("colOff") / EMU_PER_PIXEL
    return Corner(number("row") + 1, number("col") + 1, down, right)


def _rectangle(place: Element) -> tuple[float, float, float, float]:
    """
    Izquierda, arriba, ancho y alto de lo que ocupa un hijo de un grupo. Si va girado cerca de
    90 o 270 grados se guarda sin girar: lo que ocupa tiene los lados cambiados.
    """
    offset, extent = place.find(f"{DRAW}off"), place.find(f"{DRAW}ext")
    if offset is None or extent is None:
        return 0, 0, 0, 0
    x, y = int(offset.get("x", "0")), int(offset.get("y", "0"))
    width, height = int(extent.get("cx", "0")), int(extent.get("cy", "0"))
    if lies_down(degrees(place.get("rot"))):
        return x + (width - height) / 2, y + (height - width) / 2, height, width
    return x, y, width, height


def lies_down(angle: float) -> bool:
    """Si el giro está más cerca de la vertical que de la horizontal."""
    return _HALF_TURN / 4 <= angle % _HALF_TURN < _HALF_TURN * 3 / 4


def _kind(name: str) -> str:
    if name in _ROUND:
        return "ellipse"
    if name in _LINES:
        return "line"
    return "roundRect" if name == "roundRect" else "rect"


def _radius(geometry: Element) -> float:
    guide = geometry.find(f"{DRAW}avLst/{DRAW}gd")
    formula = guide.get("fmla", "") if guide is not None else ""
    return percent(formula.removeprefix("val ")) if formula.startswith("val ") else _RADIUS


def _is_hidden(item: Element) -> bool:
    return any(is_true(name.get("hidden")) for name in item.iterfind(f"*/{_XDR}cNvPr"))


def _target(relations: dict[str, Relation], kind: str) -> str | None:
    """Destino de la primera relación de ese tipo que está dentro del libro."""
    full = f"{DOC_REL}/{kind}"
    return next((r.target for r in relations.values() if r.kind == full and not r.external), None)
