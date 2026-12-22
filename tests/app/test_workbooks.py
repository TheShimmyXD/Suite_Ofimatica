"""Abrir y guardar sin cambios deja cada parte idéntica, en los fixtures y en los libros reales."""

from __future__ import annotations

import zipfile

import pytest

from app.workbooks import copy_workbook
from paths import FIXTURES_DIR, SAMPLES_DIR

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
