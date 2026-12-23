"""Qué celdas nombra una fórmula, y en qué hoja."""

from __future__ import annotations

import pytest

from domain.formulas.areas import areas_in


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("C9", [(None, "C9")]),
        ("$C$9+B2*2", [(None, "C9"), (None, "B2")]),
        ("SUM(C9:$D10,A1)", [(None, "C9:D10"), (None, "A1")]),
        ("Hoja2!C9", [("Hoja2", "C9")]),
        ("'Mi hoja''s'!C9:D9", [("Mi hoja's", "C9:D9")]),
        ("SUM(B:C)", [(None, "B1:C1048576")]),
        ("SUM(3:$2)", [(None, "A2:XFD3")]),
        ('"C9"&A1', [(None, "A1")]),
        ("LOG10(A1)", [(None, "A1")]),
        ("Ventas[C9]+[1]Hoja1!C9", []),
        ("Tasa_C9+ABC", []),
        ("ZZZ9", []),
    ],
)
def test_areas_of_a_formula(text, expected):
    assert [(sheet, str(area)) for sheet, area in areas_in(text)] == expected
