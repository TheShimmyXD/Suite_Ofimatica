"""Las reglas de un filtro que no salen de un caso entero de Excel (tests/app/test_excel_filtering)."""

from __future__ import annotations

from datetime import date

import pytest

from domain.sheets.cells import Cell, CellError, Formula, Sheet
from domain.sheets.editing import EditError
from domain.sheets.filtering import (
    AverageSide,
    ChosenValues,
    Comparison,
    Condition,
    Conditions,
    OtherFilter,
    TopItems,
    as_saved,
    grown_below,
    planned_filter,
    typed_condition,
)
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle

GENERAL = CellStyle()
DAY = CellStyle(number_format_id=14, number_format="mm-dd-yy", number_format_is_builtin=True)
HOUR = CellStyle(number_format_id=20, number_format="h:mm", number_format_is_builtin=True)
STYLES = [GENERAL, DAY, HOUR]
TODAY = date(2026, 12, 24)


def column(*values, style=0) -> Sheet:
    """Una lista en A, con su encabezado en la primera fila."""
    cells = [Cell("Título"), *(Cell(value, style=style) for value in values)]
    return Sheet(rows={row: {1: cell} for row, cell in enumerate(cells, 1)})


def shown(sheet: Sheet, rule, **options) -> list[int]:
    """Qué valores quedan a la vista, contados desde 1."""
    area = Area(1, 1, len(sheet.rows), 1)
    plan = planned_filter(sheet, area, {1: rule}, STYLES, **options)
    return [row - 1 for row in range(2, area.bottom + 1) if row not in plan.hidden]


def test_two_numbers_equal_in_fifteen_digits_are_the_same():
    sheet = column(0.1 + 0.2, 0.3, 0.30001)
    assert shown(sheet, Conditions((Condition(Comparison.NOT_EQUAL, "0.3"),))) == [3]


def test_dates_of_a_1904_book_are_four_years_later():
    sheet = column(0.0, 366.0, style=1)
    assert shown(sheet, ChosenValues(dates=((1904, 1, 1),)), uses_1904=True) == [1]
    assert shown(sheet, ChosenValues(dates=((1904, 1, 1),))) == []


def test_an_hour_is_not_a_date_and_goes_by_its_text():
    sheet = column(0.5, style=2)
    assert shown(sheet, ChosenValues(dates=((1900, 1),))) == []
    assert shown(sheet, ChosenValues(("12:00",), dates=((1900, 1),))) == [1]


def test_a_date_with_hours_is_found_by_its_minute():
    sheet = column(46052 + 13.5 / 24, 46052 + 13.75 / 24, style=1)
    assert shown(sheet, ChosenValues(dates=((2026, 1, 30, 13, 30),))) == [1]
    assert shown(sheet, ChosenValues(dates=((2026, 1, 30, 13),))) == [1, 2]


def test_every_column_has_to_agree():
    sheet = Sheet(
        rows={r: {1: Cell(a), 2: Cell(b)} for r, (a, b) in enumerate([("x", "y"), (1.0, 1.0), (1.0, 2.0), (2.0, 1.0)], 1)}
    )  # fmt: skip
    ones = ChosenValues(("1",))
    assert planned_filter(sheet, Area(1, 1, 4, 2), {1: ones, 2: ones}, STYLES).hidden == {3, 4}


def test_limits_are_told_by_column():
    plan = planned_filter(column(1.0, 2.0, 6.0), Area(1, 1, 4, 1), {1: AverageSide(True)}, STYLES)
    assert (plan.limits, plan.hidden) == ({1: 3.0}, {2, 3})


def test_the_average_itself_is_on_neither_side():
    sheet = column(1.0, 2.0, 3.0)
    assert [shown(sheet, AverageSide(side)) for side in (True, False)] == [[3], [1]]


@pytest.mark.parametrize(
    ("sheet", "rule"),
    [
        (column(1.0, CellError("#N/A")), TopItems(1)),
        (column("a"), AverageSide(True)),
        (column(1.0), OtherFilter("colorFilter")),
    ],
)
def test_what_cannot_be_filtered_is_refused(sheet, rule):
    with pytest.raises(EditError):
        shown(sheet, rule)


def test_a_column_outside_the_list_is_refused():
    with pytest.raises(EditError):
        planned_filter(column(1.0), Area(1, 1, 2, 1), {2: ChosenValues(("1",))}, STYLES)


def test_the_list_grows_until_an_empty_row():
    sheet = column(1.0, 2.0)
    sheet.rows[4] = {1: Cell(None, Formula("A1"))}
    sheet.rows[5] = {1: Cell(None, style=1), 2: Cell("fuera")}
    sheet.rows[6] = {1: Cell(9.0)}
    assert grown_below(sheet, Area(1, 1, 2, 1)) == Area(1, 1, 4, 1)


@pytest.mark.parametrize(
    ("comparison", "typed", "text"),
    [
        (Comparison.GREATER, "1,5", "1.5"),
        (Comparison.GREATER, "30/01/2026", "46052"),
        (Comparison.LESS, "50%", "0.5"),
        (Comparison.NOT_EQUAL, "falso", "FALSE"),
        (Comparison.NOT_EQUAL, "#N/D", "#N/A"),
        (Comparison.NOT_EQUAL, "*a", "*a"),
        (Comparison.NOT_EQUAL, "", " "),
        (Comparison.EQUAL, "1,5", "1,5"),
        (Comparison.GREATER, "=x", "=x"),
    ],
)
def test_what_is_typed_goes_to_the_file_as_excel_writes_it(comparison, typed, text):
    assert typed_condition(comparison, typed, TODAY) == Condition(comparison, text)


def test_equal_to_is_saved_as_a_list_of_values():
    def equal(*texts: str, needs_all: bool = False) -> Conditions:
        return Conditions(tuple(Condition(Comparison.EQUAL, t) for t in texts), needs_all)

    assert as_saved(equal(" a", "~*")) == ChosenValues(("a", "*"))
    assert as_saved(equal("a", "")) == ChosenValues(("a",), has_blanks=True)
    assert as_saved(equal("a", needs_all=True)) == ChosenValues(("a",))
    for rule in (equal("a", "b", needs_all=True), equal("a", "b*"), TopItems(3)):
        assert as_saved(rule) == rule
