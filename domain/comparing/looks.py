"""
Un formato de celda escrito de una sola manera, para comparar el de dos versiones.

Excel escribe al guardar de otra forma lo mismo: medido en tests/fixtures/versions/looks.xlsx.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass, replace
from itertools import groupby

from domain.formats.file_code import to_local
from domain.formats.format_code import FormatCode, FormatError, Kind, Section, Token, parse_format
from domain.sheets.cell_text import format_code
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

# Los colores de letra y de fondo del sistema. Sin color, Excel usa esos.
_SYSTEM_FRONT, _SYSTEM_BACK = 64, 65
# Excel guarda el tinte en un entero de 16 bits: 0,6 vuelve como 0,59999389629810485.
_TINT_DIGITS = 3


@dataclass(frozen=True, slots=True)
class Look:
    """Dos celdas que se ven igual tienen el mismo, aunque sus archivos lo escriban distinto."""

    number: Hashable
    font: Font
    fill: Fill
    border: Border
    alignment: Alignment
    is_locked: bool
    is_hidden: bool


def look_of(style: CellStyle) -> Look:
    font, border, alignment = style.font, style.border, style.alignment
    return Look(
        number=_number(style),
        font=replace(
            font,
            underline=None if font.underline == "none" else font.underline,
            color=_color(font.color, _SYSTEM_FRONT),
        ),
        fill=_fill(style.fill),
        border=Border(
            _side(border.left), _side(border.right), _side(border.top), _side(border.bottom)
        ),
        alignment=replace(
            alignment,
            horizontal=None if alignment.horizontal == "general" else alignment.horizontal,
            vertical=None if alignment.vertical == "bottom" else alignment.vertical,
        ),
        is_locked=style.is_locked,
        is_hidden=style.is_hidden,
    )


def _number(style: CellStyle) -> Hashable:
    """Lo que hace el formato de número; si no se entiende, su texto."""
    code = format_code(style)
    try:
        parsed = parse_format(to_local(code) or "General")
    except FormatError:
        return code
    return FormatCode(
        tuple(_joined(section) for section in parsed.numbers),
        None if parsed.text is None else _joined(parsed.text),
    )


def _joined(section: Section) -> Section:
    """Con los textos seguidos en uno: entre comillas o letra por letra es lo mismo."""
    tokens: list[Token] = []
    for kind, group in groupby(section.tokens, key=lambda token: token.kind):
        if kind is Kind.LITERAL:
            tokens.append(Token(kind, "".join(token.text for token in group)))
        else:
            tokens.extend(group)
    return replace(section, tokens=tuple(tokens))


def _fill(fill: Fill) -> Fill:
    if fill.gradient is not None:
        stops = tuple((place, _color(color)) for place, color in fill.gradient.stops)
        return Fill(gradient=Gradient(fill.gradient.kind, fill.gradient.degrees, stops))
    if fill.pattern in (None, "none"):
        return Fill()
    front = _color(fill.foreground, _SYSTEM_FRONT)
    if fill.pattern == "solid":
        # Tapa todo el fondo: el otro color no se ve.
        return Fill("solid", front)
    return Fill(fill.pattern, front, _color(fill.background, _SYSTEM_BACK))


def _side(side: Side) -> Side:
    if side.style in (None, "none"):
        return Side()
    return Side(side.style, _color(side.color, _SYSTEM_FRONT))


def _color(color: Color | None, system: int | None = None) -> Color | None:
    """system es el color del sistema que va ahí si no se dice ninguno."""
    if color is None or color.kind is ColorKind.AUTO:
        return None
    if color.kind is ColorKind.INDEXED and color.value == system:
        return None
    value = color.value
    if isinstance(value, str):
        # Las dos primeras cifras son la transparencia, que Excel no usa en las celdas.
        value = value[-6:].upper()
    return Color(color.kind, value, round(color.tint, _TINT_DIGITS))
