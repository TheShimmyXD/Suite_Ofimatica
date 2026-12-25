"""Qué celdas de una hoja protegida no se pueden editar, comparado con mirarlas una por una."""

from __future__ import annotations

import pytest

from app.workbooks import open_workbook
from domain.sheets.cells import ColumnFormat, Sheet
from domain.sheets.protection import EditableRange, Permission, SheetProtection, locked_cell
from domain.sheets.protection_key import ProtectionKey
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from paths import FIXTURES_DIR
from tests.fixtures.protected_book import FREE

BOOK = open_workbook(FIXTURES_DIR / "protected.xlsx")
SHEET, STYLES = BOOK.sheet(0), BOOK.info.styles
CLOSED = SheetProtection(frozenset())


def is_locked(style: int) -> bool:
    return STYLES[style].is_locked


def found(area: str, protection: SheetProtection = CLOSED) -> tuple[int, int] | None:
    return locked_cell(SHEET, Area.parse(area), protection, is_locked)


@pytest.mark.parametrize(
    ("area", "locked"),
    [
        ("B2", (2, 2)), ("C2", None), ("C2:C6", None), ("B2:C2", (2, 2)), ("C2:D2", (2, 4)),
        ("C6:C9", (8, 3)), ("H2:I5", None), ("H2:I6", (6, 8)), ("E2:F2", None), ("E3:F3", (3, 6)),
        ("E2:F3", (3, 6)), ("E3", None), ("C2:F2", (2, 4)), ("A20", (20, 1)),
    ],
)  # fmt: skip
def test_first_locked_cell(area: str, locked: tuple[int, int] | None) -> None:
    assert found(area) == locked


@pytest.mark.parametrize(
    ("area", "is_free"),
    [
        (Area(9, 1, 9, MAX_COLUMN), True),
        (Area(8, 1, 9, MAX_COLUMN), False),
        (Area(1, 11, MAX_ROW, 11), True),
        (Area(1, 11, MAX_ROW, 12), False),
        (Area(1, 3, MAX_ROW, 3), False),
        (Area(1, 1, MAX_ROW, MAX_COLUMN), False),
    ],
)
def test_whole_lines(area: Area, is_free: bool) -> None:
    assert (locked_cell(SHEET, area, CLOSED, is_locked) is None) is is_free


@pytest.mark.parametrize("top", range(1, 11))
@pytest.mark.parametrize("height", [0, 1, 3])
def test_it_is_the_same_as_looking_at_every_cell(top: int, height: int) -> None:
    for left in range(1, 13):
        for right in range(left, 14):
            area = Area(top, left, top + height, right)
            wanted = any(
                is_locked(SHEET.style_at(row, column))
                for row in range(area.top, area.bottom + 1)
                for column in range(area.left, area.right + 1)
            )
            assert (locked_cell(SHEET, area, CLOSED, is_locked) is not None) is wanted, area


def test_a_band_of_free_columns_ends_where_it_ends() -> None:
    sheet = Sheet(column_formats=[ColumnFormat(5, 7, style=FREE)])
    for area, is_free in ((Area(1, 6, 3, 7), True), (Area(1, 6, 3, 9), False)):
        assert (locked_cell(sheet, area, CLOSED, is_locked) is None) is is_free


def test_a_range_without_a_key_can_be_edited() -> None:
    free = EditableRange("Abierto", (Area.parse("B2:B3"),))
    asks = EditableRange("ConClave", (Area.parse("B4"),), ProtectionKey(old="C6AE"))
    protection = SheetProtection(frozenset({Permission.SORT}), None, (free, asks))
    assert found("B2:C3", protection) is None
    assert found("B2:B4", protection) == (4, 2)
    assert protection.allows(Permission.SORT)
    assert not protection.allows(Permission.FILTER)
