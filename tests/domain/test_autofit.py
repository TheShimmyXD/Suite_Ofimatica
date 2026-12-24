"""El autoajuste de una columna pide los mismos píxeles que en Excel."""

from __future__ import annotations

import json

import pytest

from domain.sheets.autofit import fitted_pixels, longest_line
from domain.sheets.styles import Font
from tests.fixtures.excel_sizes import BANK

FITS = [item for item in json.loads(BANK.read_text(encoding="utf-8"))["fits"] if item[4]]
# Hasta 2 píxeles de más o de menos: contabilidad, notación científica con General, un salto de línea
# sin ajuste y una sangría de 5.
CLOSE = 2


def difference(item: list) -> int:
    value, look, points, _, text = item
    font = Font(
        name=look.get("font", "Calibri"),
        size=float(look.get("size", 11)),
        bold=look.get("bold", False),
        italic=look.get("italic", False),
    )
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    is_general = "number_format" not in look and (is_number or value == "=1/3")
    if look.get("wrap"):
        # 80 píxeles mide la columna de un libro nuevo.
        width = round(look["width"] * 7 + 5) if "width" in look else 80
        found = longest_line(text, font, width)
    else:
        found = fitted_pixels(text, font, is_general=is_general)
    return found + 9 * look.get("indent", 0) - round(points * 96 / 72)


def test_almost_every_text_takes_the_same_pixels_as_in_excel():
    wrong = {str(item[:2]): step for item in FITS if (step := difference(item))}
    assert len(wrong) <= 9, wrong
    assert all(abs(step) <= CLOSE for step in wrong.values()), wrong


@pytest.mark.parametrize("name", ["Cambria", "Times New Roman"])
def test_a_font_without_measures_is_estimated(name):
    assert 60 < fitted_pixels("arena lavada", Font(name=name, size=11.0)) < 110
