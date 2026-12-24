"""La validación de datos de un libro: lo que el banco de Excel no cubre."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.validation import RefusedEntry, ValidationBook
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import CellError
from domain.sheets.references import Area
from domain.validation.admitting import admits
from domain.validation.rules import CheckKind, Validation
from paths import FIXTURES_DIR
from tests.fixtures.structured_book import cell, rows_xml
from tests.fixtures.validated_book import Check, rule_xml
from tests.fixtures.xlsx_package import Book, build_parts, write_book

TYPED = 1


def book_with(folder, check: Check, texts: dict[str, object], ref: str = "B1") -> OpenWorkbook:
    """Un libro cuya segunda hoja lleva esos valores y esa regla."""
    rows: dict[int, list[str]] = {}
    for place, value in texts.items():
        rows.setdefault(int(place[1:]), []).append(cell(place, value))
    rules = f'<dataValidations count="1">{rule_xml(check, ref)}</dataValidations>'
    path = folder / "regla.xlsx"
    write_book(path, build_parts(Book(["<sheetData/>", rows_xml(rows, {}) + rules])))
    book = open_workbook(path)
    book.recalculate()
    return book


def refused(book: OpenWorkbook, row: int, column: int, sheet: int = TYPED) -> RefusedEntry:
    with pytest.raises(RefusedEntry) as found:
        ValidationBook().check(book, sheet, (row, column))
    return found.value


@pytest.fixture
def validated() -> OpenWorkbook:
    book = open_workbook(FIXTURES_DIR / "validated.xlsx")
    book.recalculate()
    return book


def test_a_whole_column_is_offered_up_to_its_last_value(tmp_path):
    texts = {"A1": "uno", "A2": "dos", "B1": "uno"}
    book = book_with(tmp_path, Check("list", first="$A:$A"), texts)
    assert ValidationBook().choices(book, TYPED, (1, 2)).items == ["uno", "dos"]


def test_indirect_without_a_sheet_reads_the_sheet_of_its_rule(tmp_path):
    texts = {"A1": "uno", "A2": "dos", "B1": "tres"}
    book = book_with(tmp_path, Check("list", first='INDIRECT("A1:A2")'), texts)
    assert ValidationBook().choices(book, TYPED, (1, 2)).items == ["uno", "dos"]
    refused(book, 1, 2)


def test_what_the_suite_cannot_calculate_is_admitted_and_said(tmp_path):
    texts = {"A1": "uno", "B1": "tres"}
    for first in ("NOEXISTE($A$1)", 'INDEX(INDIRECT("A1:A2"),1)'):
        book = book_with(tmp_path, Check("list", first=first), texts)
        ValidationBook().check(book, TYPED, (1, 2))
        assert "no calcula" in ValidationBook().choices(book, TYPED, (1, 2)).note


def test_an_alert_says_the_text_of_its_rule_or_the_one_of_excel(validated):
    book = validated
    plain = refused_typed(book, 2, 9.0)
    assert (plain.severity, plain.title) == ("stop", "Suite Ofimática")
    assert plain.text.startswith("Este valor no coincide")
    warning = refused_typed(book, 4, 9.0)
    assert (warning.severity, warning.title) == ("warning", "Ojo")
    assert warning.text == "Va de 1 a 7.\n\n¿Desea continuar?"
    information = refused_typed(book, 5, 9.0)
    assert (information.severity, information.text) == ("information", "Va de 1 a 7.")


def refused_typed(book: OpenWorkbook, row: int, value: float):
    book.set_cell(TYPED, row, 2, value)
    book.recalculate()
    return refused(book, row, 2).alert


def test_without_its_alert_a_rule_lets_everything_in(validated):
    validated.set_cell(TYPED, 8, 2, 9.0)
    validated.recalculate()
    ValidationBook().check(validated, TYPED, (8, 2))


def test_the_message_of_a_cell_and_none_where_there_is_nothing_to_show(validated):
    rules = ValidationBook()
    view = rules.cell_view(validated, TYPED, (9, 2))
    assert (view.has_list, view.title, view.text) == (False, "Cantidad", "Un entero\nde 1 a 7.")
    assert rules.cell_view(validated, TYPED, (2, 2)) is None
    assert rules.cell_view(validated, TYPED, (1, 1)) is None
    assert rules.choices(validated, TYPED, (2, 2)).items == []


def test_the_rules_are_read_again_when_the_sheet_is_another(tmp_path):
    texts = {"A1": "uno", "B1": "uno"}
    rules = ValidationBook()
    one = book_with(tmp_path, Check("list", first='"uno,dos"'), texts)
    assert rules.choices(one, TYPED, (1, 2)).items == ["uno", "dos"]
    other = book_with(tmp_path, Check("list", first='"tres"'), texts)
    assert rules.choices(other, TYPED, (1, 2)).items == ["tres"]


def test_a_list_tells_a_number_from_a_logical_and_never_takes_an_error():
    rule = Validation(CheckKind.LIST, (Area(1, 1, 1, 1),), formulas=("A1",))
    assert not admits(rule, 1.0, listed=[True])
    assert admits(rule, True, listed=[True])
    assert not admits(rule, CellError("#N/A"), listed=[CellError("#N/A")])
    assert not admits(replace(rule, items=("#N/D",)), CellError("#N/A"))
