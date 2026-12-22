"""Abrir y guardar sin cambios deja cada parte idéntica, en los fixtures y en los libros reales."""

from __future__ import annotations

import zipfile
from dataclasses import replace

import pytest

from app.workbooks import copy_workbook, open_workbook
from domain.sheets.cells import Formula
from paths import FIXTURES_DIR, SAMPLES_DIR
from tests.openpyxl_compare import differences

FIXTURES = sorted(FIXTURES_DIR.glob("*.xlsx"))
# Los libros reales no están en Git: donde falten, sus casos no existen.
SAMPLES = sorted(SAMPLES_DIR.glob("*.xls[xm]"))
BOOKS = [pytest.param(path, id=path.stem) for path in FIXTURES]
# Los reales van por número: su nombre no sale en los informes.
BOOKS += [pytest.param(path, id=f"sample{i}") for i, path in enumerate(SAMPLES, 1)]


def read_entries(path) -> list[tuple]:
    with zipfile.ZipFile(path) as book:
        return [(i.filename, i.date_time, i.compress_type, book.read(i)) for i in book.infolist()]


@pytest.mark.parametrize("source", BOOKS)
def test_copy_keeps_every_part(source, tmp_path):
    target = tmp_path / "copy.xlsx"
    before = source.read_bytes()
    entries = read_entries(source)
    # Se compara con == fuera del assert para que un fallo no imprima el libro.
    same = copy_workbook(source, target) == len(entries) and read_entries(target) == entries
    assert same, "la copia no es idéntica"
    untouched = source.read_bytes() == before
    assert untouched, "el original cambió"


@pytest.mark.filterwarnings("ignore::UserWarning:openpyxl")
@pytest.mark.parametrize("source", BOOKS)
def test_content_matches_openpyxl(source):
    found = differences(source, open_workbook(source))
    assert not found, f"{len(found)} diferencias; las primeras: {found[:5]}"


def test_sheet_is_read_once():
    book = open_workbook(FIXTURES_DIR / "cells.xlsx")
    assert book.sheet(0) is book.sheet(0)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"value": "otro"}, "valor"),
        ({"style": 1}, "estilo"),
        ({"formula": Formula("1+1")}, "fórmula"),
    ],
)
def test_comparison_notices_a_change(change, expected):
    book = open_workbook(FIXTURES_DIR / "cells.xlsx")
    row = book.sheet(0).rows[2]
    row[1] = replace(row[1], **change)
    found = differences(FIXTURES_DIR / "cells.xlsx", book)
    assert any(item.startswith(expected) and item.endswith("A2") for item in found)


@pytest.mark.parametrize("source", BOOKS)
def test_every_picture_exists_in_the_book(source):
    book = open_workbook(source)
    pictures = [
        shape.picture.part
        for index in range(len(book.info.sheets))
        for drawing in book.drawings(index)
        for shape in drawing.shapes
        if shape.picture
    ]
    assert all(book.part(name) for name in pictures)
