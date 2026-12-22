"""Colores del libro en RGB."""

from __future__ import annotations

import pytest

from domain.sheets.colors import Palette, mix
from domain.sheets.styles import Color, ColorKind


@pytest.mark.parametrize(
    ("color", "expected"),
    [
        (None, None),
        (Color(ColorKind.AUTO), None),
        (Color(ColorKind.RGB, "FF9C0006"), "#9c0006"),
        (Color(ColorKind.THEME, 0), "#ffffff"),
        (Color(ColorKind.THEME, 4), "#4f81bd"),
        (Color(ColorKind.INDEXED, 10), "#ff0000"),
        # 64 es el color de texto de Windows.
        (Color(ColorKind.INDEXED, 64), None),
        (Color(ColorKind.THEME, 1, 0.5), "#808080"),
        (Color(ColorKind.THEME, 0, -0.25), "#bfbfbf"),
    ],
)
def test_css(color, expected):
    assert Palette().css(color) == expected


def test_color_of_a_number_format():
    palette = Palette()
    names = (None, "ROJO", "COLOR10", "COLOR 3")
    assert [palette.css_of_format(name) for name in names] == [
        None,
        "#ff0000",
        "#008000",
        "#ff0000",
    ]


def test_mix():
    assert mix("#000000", "#ffffff", 0.25) == "#bfbfbf"
