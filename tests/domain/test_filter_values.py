"""La lista de valores de un filtro: lo que no está en el banco de Excel."""

from __future__ import annotations

import pytest

from domain.sheets.filter_values import ColumnKind, filter_values, kind_of, sorting_kind
from domain.sheets.filtering import ChosenValues, Seen

MAX_ITEMS = 10_000


def number(value: float) -> Seen:
    return Seen(value, str(value), None, str(value))


def date(text: str, *parts: int) -> Seen:
    return Seen(1.0, text, parts, text)


def test_only_the_first_ones_fit():
    found = filter_values([number(n) for n in range(MAX_ITEMS)], None)
    assert (len(found.texts), found.is_cut) == (MAX_ITEMS, False)
    days = [date(f"dia {n}", 1900 + n, 1, 1, 0, 0, 0) for n in range(2)]
    found = filter_values([*days, *map(number, range(MAX_ITEMS))], None)
    assert (len(found.dates), len(found.texts), found.is_cut) == (2, MAX_ITEMS - 2, True)


def test_a_date_chosen_by_its_text_is_marked_whatever_the_other_formats():
    """Otros programas guardan las fechas como textos, y la misma puede verse de dos formas."""
    day = (2026, 1, 30, 0, 0, 0)
    cells = [date("30/01/2026", *day), date("30 ene", *day)]
    found = filter_values(cells, ChosenValues(("30/01/2026",)))
    assert [(item.parts, item.is_marked) for item in found.dates] == [((2026, 1, 30), True)]


# El cuadro Ordenar de Excel, medido el 2026-12-25: n es un número, t un texto y f una fecha.
@pytest.mark.parametrize(
    ("column", "kind"),
    [
        ("tttttt", ColumnKind.TEXT),
        ("nnnnnn", ColumnKind.NUMBER),
        ("ffffff", ColumnKind.DATE),
        ("nnnntt", ColumnKind.NUMBER),
        ("ttnnnn", ColumnKind.NUMBER),
        ("ttttnn", ColumnKind.TEXT),
        ("nnnttt", ColumnKind.TEXT),
        ("tttnnn", ColumnKind.NUMBER),
        ("", ColumnKind.TEXT),
    ],
)
def test_the_kind_that_names_the_order_of_a_column(column, kind):
    text = Seen("b", "b", None, "b")
    cells = {"n": number(3), "t": text, "f": date("03/01/2026", 2026, 1, 3, 0, 0, 0)}
    kinds = [kind_of(cells[letter]) for letter in column]
    assert sorting_kind(kinds) is kind
    assert sorting_kind([*kinds, kind_of(Seen(None, "", None, ""))]) is kind
