"""Qué se lee de la protección de una hoja y de las marcas de sus celdas."""

from __future__ import annotations

import pytest

from app.workbooks import open_workbook
from domain.sheets.merging import Merge
from domain.sheets.protection import Permission, SheetProtection
from domain.sheets.references import Area
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from services.ooxml.protection_reader import read_protection
from tests.fixtures.protected_book import FREE_HIDDEN, PASSWORD, PERMISSIONS, SHEETS

BOOK = FIXTURES_DIR / "protected.xlsx"
SELECTING = {Permission.SELECT_LOCKED, Permission.SELECT_UNLOCKED}


def protection(name: str) -> SheetProtection | None:
    part = f"xl/worksheets/sheet{list(SHEETS).index(name) + 1}.xml"
    return read_protection(read_workbook(BOOK).parts[part].data, part)


def test_a_sheet_that_was_unprotected_keeps_the_tag_and_is_free() -> None:
    assert protection("Restos") is None


@pytest.mark.parametrize(
    ("name", "allowed"),
    [
        ("Cerrada", SELECTING),
        ("SinElegir", {Permission.SELECT_UNLOCKED}),
        ("NadaElegir", set()),
        ("SinObjetos", SELECTING | {Permission.OBJECTS, Permission.SCENARIOS}),
        *((name, SELECTING | {Permission(name)}) for name in PERMISSIONS),
    ],
)
def test_what_the_sheet_allows(name: str, allowed: set[Permission]) -> None:
    assert protection(name).allowed == allowed


def test_keys_and_ranges() -> None:
    assert protection("Cerrada").key is None
    assert protection("Clave").key.opens_with(PASSWORD)
    opened, closed = protection("Rangos").ranges
    assert (opened.name, opened.areas, opened.key) == ("Abierto", (Area.parse("B2"),), None)
    assert closed.key.opens_with(PASSWORD)


def test_locked_and_hidden_cells() -> None:
    book = open_workbook(BOOK)
    sheet, styles = book.sheet(0), book.info.styles
    marks = [(styles[s].is_locked, styles[s].is_hidden) for s in range(FREE_HIDDEN + 1)]
    assert marks == [(True, False)] * 3 + [(False, False), (True, True), (False, True)]
    # Una celda que no está en el archivo toma lo de su fila o su columna.
    assert not styles[sheet.style_at(9, 21)].is_locked
    assert not styles[sheet.style_at(30, 11)].is_locked
    assert styles[sheet.style_at(30, 12)].is_locked


def test_a_copied_style_takes_its_protection_to_the_file(tmp_path) -> None:
    """Al combinar, la vecina toma el estilo de la esquina, que es libre."""
    book = open_workbook(BOOK)
    index = list(SHEETS).index("Restos")
    book.merge_cells(index, Area.parse("C5:D5"), Merge.MERGE)
    book.save_as(tmp_path / "salida.xlsx")
    saved = open_workbook(tmp_path / "salida.xlsx")
    assert not saved.info.styles[saved.sheet(index).style_at(5, 4)].is_locked
