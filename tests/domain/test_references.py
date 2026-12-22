from __future__ import annotations

import pytest

from domain.sheets.references import MAX_COLUMN, Area, column_letters, column_number, parse_cell


@pytest.mark.parametrize(
    ("letters", "number"),
    [("A", 1), ("Z", 26), ("AA", 27), ("ZZ", 702), ("AAA", 703), ("XFD", 16384)],
)
def test_column_names(letters, number):
    assert column_number(letters) == number
    assert column_letters(number) == letters


def test_every_column_round_trips():
    assert all(column_number(column_letters(n)) == n for n in range(1, MAX_COLUMN + 1))


def test_parse_cell_accepts_absolute_references():
    assert parse_cell("$B$3") == (3, 2)


@pytest.mark.parametrize("text", ["", "A", "3", "A0", "XFE1", "A1048577", "A1:B2", "Ñ1"])
def test_bad_cell_is_rejected(text):
    with pytest.raises(ValueError, match="no es una celda"):
        parse_cell(text)


def test_area_orders_its_corners():
    assert Area.parse("C5:A1") == Area(1, 1, 5, 3)
    assert str(Area.parse("C5:A1")) == "A1:C5"
    assert str(Area.parse("B2")) == "B2"


def test_overlap():
    area = Area.parse("B2:C3")
    assert area.overlaps(Area.parse("C3:D4"))
    assert not area.overlaps(Area.parse("D2:D3"))
