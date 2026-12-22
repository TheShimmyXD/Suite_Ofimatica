"""La dirección de INDIRECT, del español al motor. Los resultados de Excel están en el banco."""

from __future__ import annotations

import pytest

from domain.formulas.address import NO_ADDRESS, address_to_engine


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hoja1!A1", "Hoja1!A1"),
        ("F2C2", "F2C2"),
        ("B1,B3", NO_ADDRESS),
        ("SUM(A1:A3)", NO_ADDRESS),
        ("'Ventas (2024), norte'!A1", "'Ventas (2024), norte'!A1"),
        ("Tabla1[[#All],[Uno]]", "Tabla1[[#All],[Uno]]"),
    ],
)
def test_normal_address(text, expected):
    assert address_to_engine(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("F2C3", "R2C3"),
        ("f[-1]c", "R[-1]C"),
        ("FC", "RC"),
        ("F2", "R2"),
        ("C3", "C3"),
        ("Hoja1!F1C2:F3C2", "Hoja1!R1C2:R3C2"),
        ("'F1C1'!F1C1", "'F1C1'!R1C1"),
        ("Total", "Total"),
        ("R2C3", NO_ADDRESS),
        ("R1C1:F2C2", NO_ADDRESS),
        ("", NO_ADDRESS),
    ],
)
def test_row_and_column_address(text, expected):
    assert address_to_engine(text, a1_style=False) == expected
