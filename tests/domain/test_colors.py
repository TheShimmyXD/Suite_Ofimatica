"""Colores del libro en RGB."""

from __future__ import annotations

import json

import pytest

from domain.sheets.colors import Palette, adjusted, mix
from domain.sheets.styles import Color, ColorKind
from paths import FIXTURES_DIR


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


def test_tints_are_the_ones_of_excel():
    """Los diez colores del tema de Office de 2013, con 20 tintes cada uno."""
    found = json.loads((FIXTURES_DIR.parent / "excel_tints.json").read_text(encoding="utf-8"))
    theme = tuple(color for _, tint, color in found if tint == 0)
    palette = Palette(theme)
    wrong = [
        (index, tint, color)
        for index, tint, color in found
        if palette.css(Color(ColorKind.THEME, index, tint)) != f"#{color}"
    ]
    assert (len(found), wrong) == (200, [])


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


# Los tres primeros son píxeles que pintó Excel 2024 con drawings.xlsx (2026-12-22).
@pytest.mark.parametrize(
    ("color", "steps", "expected"),
    [
        ("4472C4", [("shade", 0.5)], "#2f528f"),
        ("ED7D31", [("lumMod", 0.4), ("lumOff", 0.6)], "#f8cbad"),
        ("5B9BD5", [("lumMod", 0.75)], "#2e75b6"),
        ("FF0000", [("alpha", 0.4)], "#ff000066"),
        ("4472C4", [], "#4472c4"),
        ("000000", [("tint", 0.0)], "#ffffff"),
        # Un cambio que no se conoce no toca el color.
        ("4472C4", [("hueMod", 0.5)], "#4472c4"),
    ],
)
def test_adjusted(color, steps, expected):
    assert adjusted(color, steps) == expected
