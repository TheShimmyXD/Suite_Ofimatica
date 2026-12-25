"""Los colores, las líneas y las letras de un gráfico, resueltos con el tema del libro."""

from __future__ import annotations

from xml.etree.ElementTree import Element

from domain.charts.chart import Letters
from domain.sheets.drawings import Outline
from services.ooxml.drawing_colors import read_color, read_outline, read_paint
from services.ooxml.theme_reader import DRAW, Theme
from services.ooxml.xml_names import is_true

_CHART = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
_POINT = 96 / 72
# Lo que pone Excel si el archivo no dice nada: 10 puntos en negro, y las líneas en gris.
_SIZE, _INK, _LINE = 10 * _POINT, "#000000", "#868686"


def read_solid(look: Element | None, theme: Theme) -> str | None:
    """El color de relleno; de un degradado, el primero. None si no dice o si va sin relleno."""
    for item in look if look is not None else ():
        if item.tag in (f"{DRAW}solidFill", f"{DRAW}gradFill", f"{DRAW}pattFill"):
            paint = read_paint(item, theme)
            return paint.color or (paint.gradient.stops[0][1] if paint.gradient else None)
    return None


def read_line(look: Element | None, theme: Theme, default: bool = False) -> Outline | None:
    """La línea; con default, la de Excel si el archivo no la describe."""
    if look is not None and look.find(f"{DRAW}ln") is not None:
        return read_outline(look, None, theme)
    return Outline(1.0, _LINE) if default else None


def read_letters(parent: Element | None, theme: Theme) -> Letters | None:
    """La letra de una parte del gráfico: la de su texto propio o la que dice txPr."""
    if parent is None:
        return None
    # Solo lo suyo: el título de un eje va dentro del eje y tiene su letra.
    paths = (f"{_CHART}txPr//{DRAW}defRPr", f"{_CHART}tx//{DRAW}rPr", f"{_CHART}tx//{DRAW}defRPr")
    look = next((found for path in paths if (found := parent.find(path)) is not None), None)
    if look is None:
        return None
    font, size = look.find(f"{DRAW}latin"), look.get("sz")
    family = font.get("typeface", "") if font is not None else ""
    return Letters(
        size=int(size) / 100 * _POINT if size else _SIZE,
        color=read_color(look.find(f"{DRAW}solidFill"), theme) or _INK,
        bold=is_true(look.get("b")),
        italic=is_true(look.get("i")),
        family={"+mn-lt": theme.minor, "+mj-lt": theme.major}.get(family, family),
    )


def words_of(title: Element | None) -> str:
    """El texto escrito en un título; el de una celda es el que dejó guardado."""
    if title is None:
        return ""
    lines = ["".join(run.text or "" for run in p.iter(f"{DRAW}t")) for p in title.iter(f"{DRAW}p")]
    return "\n".join(lines).strip() or title.findtext(f".//{_CHART}v", "")
