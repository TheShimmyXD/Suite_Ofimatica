"""Texto de los valores y medidas en píxeles."""

from __future__ import annotations

import pytest

from domain.sheets.cells import CellError, Sheet
from domain.sheets.display import (
    default_column_pixels,
    default_row_pixels,
    plain_text,
    width_pixels,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, ""), (True, "VERDADERO"), (2.5, "2,5"), (CellError("#N/A"), "#N/A"), ("a", "a")],
)
def test_plain_text(value, expected):
    assert plain_text(value) == expected


# 8,7109375 es el ancho de 8 dígitos con sus márgenes, según el ejemplo de ECMA-376, 18.3.1.13.
@pytest.mark.parametrize(("width", "pixels"), [(8.7109375, 61), (0, 0), (20.7109375, 145)])
def test_column_width(width, pixels):
    assert width_pixels(width) == pixels


def test_default_sizes():
    assert default_column_pixels(Sheet()) == 64
    assert default_column_pixels(Sheet(base_column_width=10)) == 80
    assert default_column_pixels(Sheet(default_column_width=8.7109375)) == 61
    assert default_row_pixels(Sheet()) == 20
    assert default_row_pixels(Sheet(default_row_height=30)) == 40
