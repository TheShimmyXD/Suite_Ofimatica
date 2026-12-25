"""Cuándo dos formatos de celda son el mismo, aunque sus archivos los escriban distinto."""

from __future__ import annotations

import pytest

from domain.comparing.looks import look_of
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


def rgb(value: str) -> Color:
    return Color(ColorKind.RGB, value)


def theme(tint: float) -> Color:
    return Color(ColorKind.THEME, 4, tint)


def number(code: str) -> CellStyle:
    return CellStyle(number_format_id=170, number_format=code, number_format_is_builtin=False)


def line(side: Side) -> CellStyle:
    return CellStyle(border=Border(left=side))


RED, YELLOW = rgb("FFFF0000"), rgb("FFFFFF00")
AUTO, FRONT, BACK = (
    Color(ColorKind.AUTO),
    Color(ColorKind.INDEXED, 64),
    Color(ColorKind.INDEXED, 65),
)

SAME = {
    "a known number": (number("d\\-mmm\\-yy"), CellStyle(number_format_id=15, number_format="d-mmm-yy")),
    "an escaped sign": (number("0;[Red]-0"), number("0;[Red]\\-0")),
    "a quoted text": (number('0" kg"'), number("0\\ \\k\\g")),
    "a solid fill": (CellStyle(fill=Fill("solid", RED)), CellStyle(fill=Fill("solid", RED, BACK))),
    "no fill": (CellStyle(), CellStyle(fill=Fill("none", RED))),
    "stripes": (CellStyle(fill=Fill("lightUp")), CellStyle(fill=Fill("lightUp", FRONT, BACK))),
    "a tint": (CellStyle(fill=Fill("solid", theme(0.6))), CellStyle(fill=Fill("solid", theme(0.59999389629810485)))),
    "transparency": (CellStyle(fill=Fill("solid", rgb("00ffff00"))), CellStyle(fill=Fill("solid", YELLOW))),
    "a line": (line(Side("thin")), line(Side("thin", AUTO))),
    "a line of the system": (line(Side("thin")), line(Side("thin", FRONT))),
    "no line": (CellStyle(), line(Side("none", RED))),
    "no underline": (CellStyle(), CellStyle(font=Font(underline="none"))),
    "bottom": (CellStyle(), CellStyle(alignment=Alignment("general", "bottom"))),
}  # fmt: skip

OTHER = {
    "decimals": (number("0.0"), number("0.00")),
    "a color": (number("0;-0"), number("0;[Red]-0")),
    "a text": (number('0" kg"'), number('0" g"')),
    "what is not understood": (number("[algo]0"), number("[otro]0")),
    "a fill": (CellStyle(fill=Fill("solid", RED)), CellStyle(fill=Fill("solid", YELLOW))),
    "a pattern": (CellStyle(fill=Fill("lightUp", RED)), CellStyle(fill=Fill("solid", RED))),
    "the back of stripes": (CellStyle(fill=Fill("lightUp", RED)), CellStyle(fill=Fill("lightUp", RED, YELLOW))),
    "a tint": (CellStyle(fill=Fill("solid", theme(0.6))), CellStyle(fill=Fill("solid", theme(0.8)))),
    "a gradient": (
        CellStyle(fill=Fill(gradient=Gradient(stops=((0.0, RED), (1.0, YELLOW))))),
        CellStyle(fill=Fill(gradient=Gradient(stops=((0.0, RED), (1.0, RED))))),
    ),
    "a line": (line(Side("thin")), line(Side("medium"))),
    "the color of a line": (line(Side("thin")), line(Side("thin", RED))),
    "the color of the letter": (CellStyle(), CellStyle(font=Font(color=RED))),
    "an underline": (CellStyle(), CellStyle(font=Font(underline="single"))),
    "a side": (CellStyle(), CellStyle(alignment=Alignment("left"))),
    "a height": (CellStyle(), CellStyle(alignment=Alignment(None, "top"))),
    "protection": (CellStyle(), CellStyle(is_locked=False)),
    "a hidden formula": (CellStyle(), CellStyle(is_hidden=True)),
}  # fmt: skip


@pytest.mark.parametrize(("one", "other"), SAME.values(), ids=SAME)
def test_the_same_look_written_another_way(one, other):
    assert look_of(one) == look_of(other)


@pytest.mark.parametrize(("one", "other"), OTHER.values(), ids=OTHER)
def test_another_look(one, other):
    assert look_of(one) != look_of(other)
