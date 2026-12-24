"""Los anchos y altos que se escriben son los que guarda Excel."""

from __future__ import annotations

import json
import re

import pytest

from domain.sheets.cells import ColumnFormat
from domain.sheets.display import width_pixels
from domain.sheets.editing import EditError
from domain.sheets.fonts import measure
from domain.sheets.lines import (
    changed_columns,
    pixels_width,
    shown_height,
    shown_width,
    typed_height,
    typed_width_pixels,
)
from domain.sheets.styles import Font
from tests.fixtures.excel_sizes import BANK

EXCEL = json.loads(BANK.read_text(encoding="utf-8"))
WIDTHS = EXCEL["widths"]
TYPED = [0.5, 1, 1.5, 2, 5, 8.43, 9.14, 10, 12.71, 14, 20.29, 33.3, 60, 100, 254.9]
_RX_COLUMN = re.compile(r'<col min="(\d+)" max="(\d+)" width="([\d.]+)"')


@pytest.mark.parametrize("seen", WIDTHS, ids=lambda seen: f"{seen['font']}")
def test_typed_widths_are_saved_as_excel_does(seen):
    font = measure(Font(name=seen["font"][0], size=float(seen["font"][1])))
    saved = {
        column: float(width)
        for first, last, width in _RX_COLUMN.findall(seen["xml"])
        for column in range(int(first), int(last) + 1)
    }
    for column, (typed, (shown, points)) in enumerate(zip(TYPED, seen["columns"], strict=True), 1):
        pixels = typed_width_pixels(typed, font)
        assert (pixels, shown_width(pixels, font)) == (round(points * 96 / 72), shown)
        assert pixels_width(pixels, font) == saved[column]
        assert width_pixels(saved[column], font) == pixels


@pytest.mark.parametrize(("typed", "shown", "saved"), EXCEL["heights"])
def test_typed_heights_are_saved_in_quarters_of_a_pixel(typed, shown, saved):
    assert typed_height(typed) == saved
    assert abs(shown_height(typed_height(typed)) - shown) <= 0.25


@pytest.mark.parametrize("wrong", [-1, 410])
def test_a_height_out_of_range_is_rejected(wrong):
    with pytest.raises(EditError):
        typed_height(wrong)


def test_changing_some_columns_splits_what_the_sheet_said():
    columns = [ColumnFormat(2, 5, 10.0), ColumnFormat(8, 8, 3.0)]
    wide = lambda item: ColumnFormat(item.first, item.last, 20.0)  # noqa: E731
    assert changed_columns(columns, 4, 6, wide) == (
        ColumnFormat(2, 3, 10.0),
        ColumnFormat(4, 5, 20.0),
        ColumnFormat(6, 6, 20.0),
        ColumnFormat(8, 8, 3.0),
    )
