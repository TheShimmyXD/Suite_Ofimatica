"""Formatos de TEXT. Las rejillas medidas en Excel están en excel_samples.json."""

from __future__ import annotations

import pytest

from domain.formats.format_code import FormatError, Kind, parse_format
from domain.formats.formatting import format_value


@pytest.mark.parametrize(
    ("value", "code", "expected"),
    [
        (1234.567, "#.##0,00", "1.234,57"),
        (-5, "0;(0)", "(5)"),
        (45293, "dd/mm/yyyy", "02/01/2024"),
        (45293, "dd/mm/aaaa", "02/01/martes"),
        (45293, "[$-409]mmmm", "January"),
        (3001234567, "000 000 0000", "300 123 4567"),
        (0.5, "# ?/?", " 1/2"),
        ("hola", "0;0;0;@!", "hola!"),
        ("hola", "0", "hola"),
    ],
)
def test_writes_like_excel(value, code, expected):
    assert format_value(value, code) == expected


@pytest.mark.parametrize("code", ["[Red]0", "0 kg", '"x', "0\\", "0@", "0;0;0;0;0", "0E0", "dd#"])
def test_rejects_what_excel_rejects(code):
    with pytest.raises(FormatError):
        parse_format(code)


def test_the_m_next_to_hours_or_seconds_is_minutes():
    kinds = [t.kind for t in parse_format("d m h m").numbers[0].tokens if t.text.strip()]
    assert kinds == [Kind.DATE, Kind.DATE, Kind.DATE, Kind.MINUTES]


def test_a_negative_date_is_an_error():
    with pytest.raises(FormatError):
        format_value(-1, "dd/mm/yyyy")
