"""Más y menos decimales: lo que no está en el banco de Excel (tests/app/test_formatting.py)."""

from __future__ import annotations

import pytest

from domain.formats.decimals import with_decimals


@pytest.mark.parametrize(
    ("code", "more", "less"),
    [
        ("0.??", "0.???", "0.?"),
        ("#", "#.0", None),
        ("0.", "0.0", "0"),
        # Las cifras de la sección del cero son el hueco de los decimales, no decimales.
        ('0.0;-0.0;"-"??', '0.00;-0.00;"-"??', '0;-0;"-"??'),
        ("0.0;@", "0.00;@", "0;@"),
        ("[h]:mm", None, None),
        ('0.0"."', '0.00"."', '0"."'),
        ("", None, None),
    ],
)
def test_decimals_of_a_code(code, more, less):
    assert (with_decimals(code, 1, None), with_decimals(code, -1, None)) == (more, less)


def test_general_starts_from_what_the_cell_shows():
    assert with_decimals("General", 1, "-0,33") == "0.000"
    assert with_decimals("General", 1, "1,5E+20") == "0.00E+00"
    assert with_decimals("General", -1, "5") is None
    assert with_decimals("General", 1, None) is None
    # Una columna donde el número no cabe.
    assert with_decimals("General", 1, "###") == "0.0"


def test_decimals_stop_where_excel_does():
    longest = "0." + "0" * 127
    assert with_decimals("0." + "0" * 126, 1, None) == longest
    assert with_decimals(longest, 1, None) is None
