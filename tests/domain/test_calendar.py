"""Los casos de Excel están en los bancos de tests/fixtures/; aquí, lo que no pasa por el motor."""

from __future__ import annotations

import pytest

from domain.formulas.calendar import LAST_DAY, datedif, from_serial, to_serial, workday


@pytest.mark.parametrize("serial", [1, 59, 60, 61, 366, 45293, LAST_DAY])
def test_a_serial_comes_back_from_its_date(serial):
    assert to_serial(*from_serial(serial)) == serial


def test_excel_believes_1900_was_a_leap_year():
    assert from_serial(60) == (1900, 2, 29)
    assert to_serial(1900, 3, 1) == 61


@pytest.mark.parametrize("date", [(1899, 12, 31), (2023, 2, 29), (2024, 13, 1)])
def test_a_date_outside_the_calendar_has_no_serial(date):
    assert to_serial(*date) is None


def test_datedif_rejects_what_excel_rejects():
    assert datedif(5, 2, "d") is None
    assert datedif(2, 5, "x") is None
    assert datedif(2, LAST_DAY + 1, "d") is None


def test_workday_stops_at_the_end_of_the_calendar():
    assert workday(45293, 10**9, set()) is None
