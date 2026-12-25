"""Lee xl/styles.xml: un CellStyle por cada formato de celda del libro."""

from __future__ import annotations

from xml.etree.ElementTree import Element

from domain.sheets.styles import (
    Alignment,
    Border,
    CellStyle,
    Color,
    ColorKind,
    Fill,
    Font,
    Gradient,
    Side,
)
from services.ooxml.xml_names import MAIN, is_true

# Formatos que el libro usa por número sin definirlos (ECMA-376, parte 1, 18.8.30).
BUILTIN_FORMATS = {
    0: "General",
    1: "0",
    2: "0.00",
    3: "#,##0",
    4: "#,##0.00",
    9: "0%",
    10: "0.00%",
    11: "0.00E+00",
    12: "# ?/?",
    13: "# ??/??",
    14: "mm-dd-yy",
    15: "d-mmm-yy",
    16: "d-mmm",
    17: "mmm-yy",
    18: "h:mm AM/PM",
    19: "h:mm:ss AM/PM",
    20: "h:mm",
    21: "h:mm:ss",
    22: "m/d/yy h:mm",
    37: "#,##0 ;(#,##0)",
    38: "#,##0 ;[Red](#,##0)",
    39: "#,##0.00;(#,##0.00)",
    40: "#,##0.00;[Red](#,##0.00)",
    45: "mm:ss",
    46: "[h]:mm:ss",
    47: "mmss.0",
    48: "##0.0E+0",
    49: "@",
}


def read_styles(root: Element) -> tuple[CellStyle, ...]:
    """Los formatos de cellXfs, en su orden: el atributo s de una celda es su posición."""
    fonts = [read_font(item) for item in root.iterfind(f"{MAIN}fonts/{MAIN}font")]
    fills = [read_fill(item) for item in root.iterfind(f"{MAIN}fills/{MAIN}fill")]
    borders = [_border(item) for item in root.iterfind(f"{MAIN}borders/{MAIN}border")]
    own_formats = read_number_formats(root)
    formats = BUILTIN_FORMATS | own_formats
    styles = []
    for item in root.iterfind(f"{MAIN}cellXfs/{MAIN}xf"):
        number = int(item.get("numFmtId", "0"))
        protection = item.find(f"{MAIN}protection")
        marks = {} if protection is None else protection.attrib
        styles.append(
            CellStyle(
                font=_at(fonts, item.get("fontId"), Font()),
                fill=_at(fills, item.get("fillId"), Fill()),
                border=_at(borders, item.get("borderId"), Border()),
                alignment=_alignment(item.find(f"{MAIN}alignment")),
                number_format_id=number,
                number_format=formats.get(number, "General"),
                number_format_is_builtin=number not in own_formats,
                is_locked=is_true(marks.get("locked"), default=True),
                is_hidden=is_true(marks.get("hidden")),
            )
        )
    return tuple(styles) or (CellStyle(),)


def read_number_formats(root: Element) -> dict[int, str]:
    """Los formatos de número que define el libro, también los que no usa ninguna celda."""
    return {
        int(item.get("numFmtId", "0")): item.get("formatCode", "")
        for item in root.iterfind(f"{MAIN}numFmts/{MAIN}numFmt")
    }


def read_indexed_colors(root: Element) -> tuple[str, ...]:
    """La tabla propia del libro, en RRGGBB; vacía si usa la de la norma."""
    path = f"{MAIN}colors/{MAIN}indexedColors/{MAIN}rgbColor"
    return tuple(item.get("rgb", "")[-6:] for item in root.iterfind(path))


def _at[T](items: list[T], index: str | None, default: T) -> T:
    position = int(index or 0)
    return items[position] if position < len(items) else default


def _value(parent: Element, tag: str) -> str | None:
    item = parent.find(f"{MAIN}{tag}")
    return None if item is None else item.get("val")


def _flag(parent: Element, tag: str) -> bool:
    """<b/> sin valor es verdadero; <b val="0"/>, falso."""
    item = parent.find(f"{MAIN}{tag}")
    return item is not None and is_true(item.get("val"), default=True)


def read_font(item: Element, name: str = "name") -> Font:
    """La letra de un formato o, con name rFont, la de un tramo de texto."""
    size = _value(item, "sz")
    underline = item.find(f"{MAIN}u")
    return Font(
        name=_value(item, name),
        size=float(size) if size else None,
        bold=_flag(item, "b"),
        italic=_flag(item, "i"),
        strike=_flag(item, "strike"),
        underline=None if underline is None else underline.get("val", "single"),
        color=read_color(item.find(f"{MAIN}color")),
    )


def read_fill(item: Element) -> Fill:
    """El relleno de un formato de celda o el de una regla."""
    pattern = item.find(f"{MAIN}patternFill")
    if pattern is None:
        return Fill(gradient=_gradient(item.find(f"{MAIN}gradientFill")))
    return Fill(
        pattern.get("patternType"),
        read_color(pattern.find(f"{MAIN}fgColor")),
        read_color(pattern.find(f"{MAIN}bgColor")),
    )


def _gradient(item: Element | None) -> Gradient | None:
    if item is None:
        return None
    stops = tuple(
        (float(stop.get("position", "0")), read_color(stop.find(f"{MAIN}color")))
        for stop in item.iterfind(f"{MAIN}stop")
    )
    return Gradient(item.get("type", "linear"), float(item.get("degree", "0")), stops)


def _border(item: Element) -> Border:
    return Border(
        *(read_side(item.find(f"{MAIN}{tag}")) for tag in ("left", "right", "top", "bottom"))
    )


def read_side(item: Element | None) -> Side:
    """Una línea del borde; sin elemento, ninguna."""
    if item is None:
        return Side()
    return Side(item.get("style"), read_color(item.find(f"{MAIN}color")))


def read_color(item: Element | None) -> Color | None:
    """El color de un elemento como <color> o <tabColor>."""
    if item is None:
        return None
    tint = float(item.get("tint", "0"))
    if (rgb := item.get("rgb")) is not None:
        return Color(ColorKind.RGB, rgb, tint)
    for kind in (ColorKind.THEME, ColorKind.INDEXED):
        if (number := item.get(kind.value)) is not None:
            return Color(kind, int(number), tint)
    return Color(ColorKind.AUTO, tint=tint)


def _alignment(item: Element | None) -> Alignment:
    if item is None:
        return Alignment()
    return Alignment(
        horizontal=item.get("horizontal"),
        vertical=item.get("vertical"),
        wrap=is_true(item.get("wrapText")),
        shrink=is_true(item.get("shrinkToFit")),
        indent=int(item.get("indent", "0")),
        rotation=int(item.get("textRotation", "0")),
    )
