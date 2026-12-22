"""El texto de una forma: párrafos y tramos con su formato."""

from __future__ import annotations

from xml.etree.ElementTree import Element

from domain.sheets.drawings import Paragraph, Run, TextBox
from services.ooxml.drawing_colors import pixels, read_color, read_paint
from services.ooxml.theme_reader import DRAW, Theme
from services.ooxml.xml_names import is_true

_PIXELS_PER_POINT = 96 / 72
_HUNDREDTHS = 100
# Lo que usa Excel si el tramo no lo dice (drawings.xlsx, 2026-12-22).
_DEFAULT_POINTS = 10.0
# Los márgenes de la norma: 0,1 pulgadas a los lados y 0,05 arriba y abajo.
_MARGINS = {"lIns": 9.6, "tIns": 4.8, "rIns": 9.6, "bIns": 4.8}
_BLACK = "#000000"


def read_text(body: Element | None, style: Element | None, theme: Theme) -> TextBox | None:
    """El texto de la forma; None si no tiene nada escrito."""
    if body is None:
        return None
    reference = style.find(f"{DRAW}fontRef") if style is not None else None
    # Sin estilo, el texto es del color de texto del tema.
    color = read_color(reference, theme) or f"#{theme.colors[1]}".lower()
    paragraphs = tuple(_paragraph(item, color, theme) for item in body.iterfind(f"{DRAW}p"))
    if not any(paragraph.runs for paragraph in paragraphs):
        return None
    properties = body.find(f"{DRAW}bodyPr")
    box = properties.attrib if properties is not None else {}
    left, top, right, bottom = (
        pixels(box.get(name), default) for name, default in _MARGINS.items()
    )
    return TextBox(
        paragraphs=paragraphs,
        anchor=box.get("anchor", "t"),
        margins=(left, top, right, bottom),
        wrap=box.get("wrap", "square") != "none",
        clips=(box.get("horzOverflow") == "clip", box.get("vertOverflow") == "clip"),
    )


def _paragraph(item: Element, color: str, theme: Theme) -> Paragraph:
    runs = []
    for piece in item:
        kind = piece.tag.removeprefix(DRAW)
        if kind in ("r", "fld"):
            text = piece.findtext(f"{DRAW}t", "")
        elif kind == "br":
            text = "\n"
        else:
            continue
        if text:
            runs.append(_run(text, piece.find(f"{DRAW}rPr"), color, theme))
    properties = item.find(f"{DRAW}pPr")
    align = properties.get("algn", "l") if properties is not None else "l"
    end = item.find(f"{DRAW}endParaRPr")
    return Paragraph(tuple(runs), align, _size(end.get("sz") if end is not None else None))


def _run(text: str, look: Element | None, color: str, theme: Theme) -> Run:
    if look is None:
        return Run(text, theme.minor, _size(None), color=color)
    latin = look.find(f"{DRAW}latin")
    name = latin.get("typeface", "") if latin is not None else ""
    # +mj-lt y +mn-lt son las dos fuentes del tema.
    family = {"": theme.minor, "+mn-lt": theme.minor, "+mj-lt": theme.major}.get(name, name)
    return Run(
        text=text,
        family=family,
        size=_size(look.get("sz")),
        bold=is_true(look.get("b")),
        italic=is_true(look.get("i")),
        underline=look.get("u", "none") != "none",
        strike=look.get("strike", "noStrike") != "noStrike",
        color=_ink(look, theme) or color or _BLACK,
    )


def _ink(look: Element, theme: Theme) -> str | None:
    """El color del tramo. Un texto con degradado se ve de su color del medio."""
    for name in ("solidFill", "gradFill"):
        fill = look.find(f"{DRAW}{name}")
        if fill is not None:
            paint = read_paint(fill, theme)
            stops = paint.gradient.stops if paint.gradient else ()
            return stops[len(stops) // 2][1] if stops else paint.color
    return None


def _size(hundredths: str | None) -> float:
    points = int(hundredths) / _HUNDREDTHS if hundredths else _DEFAULT_POINTS
    return points * _PIXELS_PER_POINT
