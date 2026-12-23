"""Notas y enlaces: el texto que cambia, el sitio de la caja nueva y qué enlace se abre."""

from __future__ import annotations

import pytest

from domain.annotations.links import Link, LinkKind, link_at
from domain.annotations.notes import place_box, spread_text
from domain.sheets.drawings import Corner
from domain.sheets.references import MAX_ROW, Area

PIECES = ["Con ", "formato", " propio"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Las dos primeras, tecleadas en Excel (2026-12-23): sigue la letra de lo que hay antes.
        ("Con formato propioX", ["Con ", "formato", " propioX"]),
        ("Con formatoX propio", ["Con ", "formatoX", " propio"]),
        ("Con forXmato propio", ["Con ", "forXmato", " propio"]),
        ("XCon formato propio", ["XCon ", "formato", " propio"]),
        ("Con propio", ["Con ", "", "propio"]),
        ("Con esa propio", ["Con esa", "", " propio"]),
        ("", ["", "", ""]),
        ("otra cosa", ["otra cosa", "", ""]),
        ("Con formato propio", PIECES),
    ],
)
def test_a_changed_text_keeps_the_look_of_what_stays(text, expected):
    found = spread_text(PIECES, text)
    assert "".join(found) == text
    assert found == expected


def test_a_text_without_pieces_has_nowhere_to_go():
    assert spread_text([], "x") == []
    assert spread_text([""], "x") == ["x"]
    assert spread_text(["", "a"], "xa") == ["", "xa"]


# Las medidas de notes.xlsx: B de 28 píxeles, E de 210, F oculta y la fila 7 de 60.
COLUMNS = {2: 28, 5: 210, 6: 0}
ROWS = {7: 60, 9: 0}


def box(cell: str) -> list[int]:
    """Las ocho medidas del ancla, como van en el archivo."""
    corners = place_box(
        Area.parse(cell), lambda row: ROWS.get(row, 20), lambda column: COLUMNS.get(column, 80)
    )
    return [n for c in corners for n in (c.column - 1, c.right, c.row - 1, c.down)]


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        # Lo que dejó Excel 2024 al poner cada nota (2026-12-23).
        ("D8", [4, 15, 6, 50, 4, 159, 11, 9]),
        ("A1", [1, 15, 0, 2, 3, 51, 4, 1]),
        ("G3:H4", [8, 15, 1, 10, 9, 79, 5, 9]),
        ("XFD30", [16381, 1, 28, 10, 16382, 65, 32, 9]),
        ("E1048576", [6, 15, 1048571, 9, 7, 79, 1048575, 8]),
    ],
)
def test_a_new_box_goes_where_excel_puts_it(cell, expected):
    assert box(cell) == expected


def test_a_box_never_leaves_the_sheet():
    hidden = place_box(Area(1, 1, 1, 1), lambda _: 0, lambda _: 0)
    assert hidden == (Corner(1, 1, 0, 0), Corner(MAX_ROW, 1, 0, 0))


@pytest.mark.parametrize(
    ("target", "place", "kind"),
    [
        ("https://example.com/", "", LinkKind.WEB),
        ("HTTP://example.com", "parte", LinkKind.WEB),
        ("mailto:nadie@example.com", "", LinkKind.WEB),
        ("", "Hoja2!A1", LinkKind.PLACE),
        ("otro%20libro.xlsx", "Hoja1!A1", LinkKind.OTHER),
        ("file:///home/x/programa", "", LinkKind.OTHER),
        ("javascript:alert(1)", "", LinkKind.OTHER),
        ("C:\\programa.exe", "", LinkKind.OTHER),
        ("https://example.com/\nfile", "", LinkKind.OTHER),
        ("https://[mal", "", LinkKind.OTHER),
        ("--help", "", LinkKind.OTHER),
    ],
)
def test_only_the_web_and_the_mail_are_opened(target, place, kind):
    assert Link(Area(1, 1, 1, 1), target, place).kind is kind


def test_an_address_says_the_whole_way():
    area = Area(1, 1, 1, 1)
    assert Link(area, "https://example.com/a", "b").address == "https://example.com/a#b"
    assert Link(area, "", "Hoja2!A1").address == "Hoja2!A1"
    assert Link(area, "https://example.com/a").address == "https://example.com/a"


def test_the_link_of_a_cell_is_the_last_that_covers_it():
    first, second = Link(Area(1, 1, 5, 5), "uno"), Link(Area(2, 2, 2, 2), "dos")
    assert link_at((first, second), 2, 2) is second
    assert link_at((first, second), 5, 5) is first
    assert link_at((first, second), 6, 1) is None
