"""Al guardar quedan en el archivo los resultados recalculados, y nada más de lo que no se editó."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import pytest

from app.workbooks import OpenWorkbook, open_workbook
from domain.formulas.inspection import formulas_in
from domain.sheets.cells import Formula, FormulaKind
from domain.sheets.references import parse_cell
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from tests.app.test_volatile import DAY, LATE, SERIAL, saved_book
from tests.app.test_workbooks import BOOKS
from tests.fixtures.xlsx_package import Book, build_parts, write_book

FORMULAS = FIXTURES_DIR / "formulas.xlsx"
RX_VALUE = re.compile(rb"<v>[^<]*</v>")


def put(book: OpenWorkbook, reference: str, content: object, sheet: int = 0) -> None:
    book.set_cell(sheet, *parse_cell(reference), content)


def results(book: OpenWorkbook) -> list[dict]:
    """Lo que da cada fórmula, y cada celda que recibe un resultado de una matriz."""
    found = []
    for index, info in enumerate(book.info.sheets):
        sheet = book.sheet(index) if info.has_cells else None
        values = {}
        for spot, formula, _ in formulas_in(sheet) if sheet else ():
            values[spot] = sheet.cell(*spot).value
            if formula.kind is FormulaKind.ARRAY and formula.area:
                area = formula.area
                for row in range(area.top, area.bottom + 1):
                    for column in range(area.left, area.right + 1):
                        cell = sheet.cell(row, column)
                        values[row, column] = cell and cell.value
        found.append(values)
    return found


def part(path, name: str) -> bytes:
    return read_workbook(path).parts[name].data


def test_the_file_keeps_what_the_window_shows(tmp_path):
    book = open_workbook(FORMULAS)
    old = results(open_workbook(FORMULAS))
    put(book, "A1", 4)
    # Llega a D3, que recibe un resultado de la matriz de D1 y no tiene fórmula propia.
    put(book, "A3", 5)
    put(book, "F2", 11)
    put(book, "A1", 7, sheet=1)
    book.recalculate()
    book.save_as(tmp_path / "a.xlsx")
    assert results(open_workbook(tmp_path / "a.xlsx")) == results(book) != old


def test_a_sheet_nobody_edited_changes_only_its_values(tmp_path):
    book = open_workbook(FORMULAS)
    put(book, "A1", 7, sheet=1)
    book.recalculate()
    book.save_as(tmp_path / "a.xlsx")
    name = book.info.sheets[0].part
    before, after = part(FORMULAS, name), part(tmp_path / "a.xlsx", name)
    assert before != after
    assert RX_VALUE.sub(b"", before) == RX_VALUE.sub(b"", after)
    changed = zip(RX_VALUE.findall(before), RX_VALUE.findall(after), strict=True)
    assert sum(old != new for old, new in changed) == 1


def test_undoing_leaves_the_sheets_as_they_were(tmp_path):
    """Donde hubo una fórmula vuelve a estar el texto compartido, y no como un resultado."""
    path = FIXTURES_DIR / "cells.xlsx"
    book = open_workbook(path)
    sheet = book.sheet(0)
    texts = [
        (row, column)
        for row, cells in sheet.rows.items()
        for column, cell in cells.items()
        if isinstance(cell.value, str) and cell.formula is None
    ]
    changes = []
    for spot in texts:
        changes.append(book.change_cells(0, {spot: (Formula("1+1"), None)}))
        book.recalculate()
    for change in reversed(changes):
        book.put_back(0, change.before)
        book.recalculate()
    put(book, "J50", 1)
    book.recalculate()
    book.save_as(tmp_path / "a.xlsx")
    name = book.info.sheets[0].part
    alone = open_workbook(path)
    put(alone, "J50", 1)
    alone.save_as(tmp_path / "b.xlsx")
    assert texts
    assert part(tmp_path / "a.xlsx", name) == part(tmp_path / "b.xlsx", name)


def test_saving_twice_writes_the_second_results(tmp_path):
    book = open_workbook(FORMULAS)
    for number, value in enumerate((4, 9)):
        put(book, "A1", value)
        book.recalculate()
        path = tmp_path / f"{number}.xlsx"
        book.save_as(path)
        assert results(open_workbook(path)) == results(book)


def test_the_date_is_that_of_the_results(tmp_path):
    """Con la fecha vieja, el libro abierto el mismo día daría por buenos los de antes."""
    moment = LATE.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    book = saved_book(tmp_path / "hoy.xlsx", f"<dcterms:modified>{moment}</dcterms:modified>")
    book.recalculate(LATE + DAY)
    put(book, "J1", 1)
    book.recalculate(LATE + DAY)
    book.save()
    again = open_workbook(book.path)
    assert again.info.saved_at == (LATE + DAY).astimezone()
    values = [again.sheet(0).cell(*parse_cell(name)).value for name in ("A1", "B1", "C1", "D1")]
    assert values == [SERIAL + 1, 99, 1, 77]
    assert again.recalculate(LATE + DAY) == {}
    assert again.recalculate(LATE + DAY * 2) == {0: {(1, 1)}}


def test_a_formula_saved_without_a_result_gets_one(tmp_path):
    """Otros programas escriben la fórmula sin calcularla, y Excel lo hace al abrir."""
    cells = (
        '<c r="A1"><f>2+3</f><v></v></c><c r="B1"><f>A1*2</f></c><c r="C1"><f>1+1</f><v>9</v></c>'
    )
    rows = f'<sheetData><row r="1">{cells}</row></sheetData>'
    write_book(tmp_path / "sin.xlsx", build_parts(Book([rows])))
    book = open_workbook(tmp_path / "sin.xlsx")
    assert book.recalculate() == {0: {(1, 1), (1, 2)}}
    assert [book.sheet(0).cell(1, column).value for column in (1, 2, 3)] == [5, 10, 9]
    assert not book.has_changes
    put(book, "J1", 1)
    book.recalculate()
    book.save()
    assert results(open_workbook(book.path)) == results(book)


def test_without_calculating_the_date_stays(tmp_path):
    book = saved_book(
        tmp_path / "hoy.xlsx", "<dcterms:modified>2024-01-02T10:00:00Z</dcterms:modified>"
    )
    before = part(book.path, "docProps/core.xml")
    put(book, "J1", 1)
    book.save()
    assert part(book.path, "docProps/core.xml") == before


@pytest.mark.parametrize("modified", ["", "<dcterms:modified/>"])
def test_a_book_without_a_date_is_saved_the_same(modified, tmp_path):
    book = saved_book(tmp_path / "hoy.xlsx", modified)
    before = part(book.path, "docProps/core.xml")
    put(book, "J1", 1)
    book.recalculate(LATE)
    book.save()
    assert part(book.path, "docProps/core.xml") == before
    assert open_workbook(book.path).sheet(0).cell(1, 1).value == SERIAL


@pytest.mark.parametrize("source", BOOKS)
def test_every_book_keeps_its_results(source, tmp_path):
    book = open_workbook(source)
    index = next(i for i, info in enumerate(book.info.sheets) if info.has_cells)
    area = book.sheet(index).used_area()
    book.set_cell(index, (area.bottom if area else 0) + 50, 1, 1)
    # Otro día: así cambian todas las que dependen de la fecha.
    book.recalculate(datetime.now() + timedelta(days=40))
    book.save_as(tmp_path / f"copia{source.suffix}")
    again = open_workbook(tmp_path / f"copia{source.suffix}")
    # Sin el contenido del libro en el mensaje si falla.
    pairs = zip(results(again), results(book), strict=True)
    assert sum(a[spot] != b[spot] for a, b in pairs for spot in b) == 0
