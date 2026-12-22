"""Los colores, rellenos y líneas de los dibujos (DrawingML), ya resueltos con el tema."""

from __future__ import annotations

from dataclasses import dataclass
from xml.etree.ElementTree import Element

from domain.sheets.colors import adjusted
from domain.sheets.drawings import Gradient, Outline
from services.ooxml.theme_reader import DRAW, Theme
from services.ooxml.xml_names import EMU_PER_PIXEL

_PERCENT = 100_000
_DEGREE = 60_000
# Los del tema, en el orden de una celda. bg y tx son los mismos lt y dk con otro nombre.
_THEME = {
    **{"lt1": 0, "bg1": 0, "dk1": 1, "tx1": 1, "lt2": 2, "bg2": 2, "dk2": 3, "tx2": 3},
    **{f"accent{number}": number + 3 for number in range(1, 7)},
    **{"hlink": 10, "folHlink": 11},
}
_FILLS = ("noFill", "solidFill", "gradFill", "blipFill", "pattFill", "grpFill")


@dataclass(frozen=True, slots=True)
class Paint:
    """Con qué se rellena: un color, un degradado o nada."""

    color: str | None = None
    gradient: Gradient | None = None


def percent(text: str | None, default: float = 0.0) -> float:
    return default if text is None else int(text) / _PERCENT


def pixels(text: str | None, default: float = 0.0) -> float:
    return default if text is None else int(text) / EMU_PER_PIXEL


def degrees(text: str | None) -> float:
    return int(text or "0") / _DEGREE


def read_color(parent: Element | None, theme: Theme) -> str | None:
    """El color que hay dentro de una etiqueta; None si no trae uno que se conozca."""
    item = next(iter(parent), None) if parent is not None else None
    if item is None:
        return None
    base = _base(item, theme)
    if base is None:
        return None
    steps = [
        (step.tag.removeprefix(DRAW), percent(step.get("val")))
        for step in item
        if step.get("val", "").lstrip("-").isdigit()
    ]
    return adjusted(base, steps)


def _base(item: Element, theme: Theme) -> str | None:
    kind, value = item.tag.removeprefix(DRAW), item.get("val", "")
    if kind == "srgbClr":
        return value
    if kind == "sysClr":
        return item.get("lastClr")
    if kind == "schemeClr" and value in _THEME:
        return theme.colors[_THEME[value]]
    return None


def read_fill(properties: Element, style: Element | None, theme: Theme) -> Paint:
    """El relleno propio de la forma; si no dice, el de su estilo."""
    # Solo los hijos directos: Excel guarda en extLst rellenos ocultos que no se pintan.
    own = next((item for item in properties if item.tag.removeprefix(DRAW) in _FILLS), None)
    if own is not None:
        return read_paint(own, theme)
    reference = style.find(f"{DRAW}fillRef") if style is not None else None
    if reference is None or reference.get("idx", "0") == "0":
        return Paint()
    return Paint(read_color(reference, theme))


def read_paint(fill: Element, theme: Theme) -> Paint:
    """Un relleno. Una trama se ve de su primer color."""
    kind = fill.tag.removeprefix(DRAW)
    if kind == "solidFill":
        return Paint(read_color(fill, theme))
    if kind == "pattFill":
        return Paint(read_color(fill.find(f"{DRAW}fgClr"), theme))
    if kind != "gradFill":
        return Paint()
    stops = [
        (percent(item.get("pos")), color)
        for item in fill.iterfind(f"{DRAW}gsLst/{DRAW}gs")
        if (color := read_color(item, theme)) is not None
    ]
    if not stops:
        return Paint()
    direction = fill.find(f"{DRAW}lin")
    angle = degrees(direction.get("ang")) if direction is not None else 0.0
    return Paint(gradient=Gradient(angle, tuple(sorted(stops))))


def read_outline(properties: Element, style: Element | None, theme: Theme) -> Outline | None:
    """El contorno: lo que diga la forma y, lo que no diga, su estilo."""
    own = properties.find(f"{DRAW}ln")
    reference = style.find(f"{DRAW}lnRef") if style is not None else None
    index = int(reference.get("idx", "0")) if reference is not None else 0
    width = theme.line_width(index)
    color = read_color(reference, theme) if index else None
    if own is not None:
        width = pixels(own.get("w"), width)
        paint = next((item for item in own if item.tag.removeprefix(DRAW) in _FILLS), None)
        if paint is not None:
            found = read_paint(paint, theme)
            color = found.color or (found.gradient.stops[0][1] if found.gradient else None)
    return Outline(width, color) if color is not None else None
