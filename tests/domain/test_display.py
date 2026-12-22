"""Texto de los valores y medidas en píxeles."""

from __future__ import annotations

import pytest

from domain.sheets.cells import CellError
from domain.sheets.display import (
    default_column_pixels,
    default_row_pixels,
    plain_text,
    width_pixels,
)
from domain.sheets.fonts import measure
from domain.sheets.styles import Font
from services.ooxml.sheet_reader import read_sheet
from tests.fixtures.xlsx_package import MAIN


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


# Medido en la VM el 2026-12-22 con libros de una celda. None: la hoja no trae sheetFormatPr.
@pytest.mark.parametrize(
    ("defaults", "font", "column", "row"),
    [
        (None, Font("Calibri", 11), 80, 20),
        (None, Font("Arial", 10), 80, 20),
        (None, Font("Calibri", 12), 88, 20),
        ('defaultRowHeight="15"', Font("Calibri", 11), 64, 20),
        ('defaultRowHeight="15"', Font("Arial", 10), 64, 17),
        ('defaultRowHeight="15"', Font("Calibri", 12), 72, 21),
        ('baseColWidth="10" defaultRowHeight="15"', Font("Calibri", 11), 80, 20),
        ('baseColWidth="12" defaultRowHeight="15"', Font("Calibri", 12), 104, 21),
        ('defaultColWidth="9.140625" defaultRowHeight="15"', Font("Calibri", 11), 64, 20),
        ('defaultRowHeight="30" customHeight="1"', Font("Arial", 10), 64, 40),
    ],
)
def test_default_sizes(defaults, font, column, row):
    inner = "" if defaults is None else f"<sheetFormatPr {defaults}/>"
    sheet = read_sheet(f'<worksheet xmlns="{MAIN}">{inner}<sheetData/></worksheet>'.encode(), [])
    measured = measure(font)
    assert default_column_pixels(sheet, measured) == column
    assert default_row_pixels(sheet, measured) == row
