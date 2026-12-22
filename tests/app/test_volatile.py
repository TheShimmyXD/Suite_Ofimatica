"""INDIRECT sigue a la celda que nombra, y TODAY cambia solo cuando cambia el día."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.cells import CellError, Formula
from domain.sheets.references import parse_cell
from paths import FIXTURES_DIR
from tests.fixtures.xlsx_package import HEAD, PKG, Book, build_parts, write_book

# 2 de enero de 2024 a las 11 y media de la noche, en la hora de aquí. En Excel es el 45293.
LATE = datetime(2024, 1, 2, 23, 30)
SERIAL = 45293
DAY = timedelta(days=1)
CORE = f"{PKG}/relationships/metadata/core-properties"
DATES = "http://purl.org/dc/terms/"


@pytest.fixture
def book() -> OpenWorkbook:
    return open_workbook(FIXTURES_DIR / "formulas.xlsx")


def put(book: OpenWorkbook, reference: str, content: object, sheet: int = 0) -> None:
    book.set_cell(sheet, *parse_cell(reference), content)


def value(book: OpenWorkbook, reference: str) -> object:
    return book.sheet(0).cell(*parse_cell(reference)).value


def test_indirect_follows_its_target_and_its_pointer(book):
    put(book, "J1", 5)
    put(book, "J2", 8)
    put(book, "K1", 1)
    put(book, "L1", Formula('INDIRECT("Hoja1!J"&K1,1)'))
    put(book, "L2", Formula("L1*10"))
    book.recalculate(LATE)
    assert value(book, "L2") == 50
    put(book, "J1", 6)
    assert book.recalculate(LATE) == {0: {(1, 12), (2, 12)}}
    put(book, "K1", 2)
    book.recalculate(LATE)
    assert value(book, "L2") == 80
    # Ya no apunta a J1: editarla no cambia nada. J2, sí.
    put(book, "J1", 7)
    assert book.recalculate(LATE) == {}
    put(book, "J2", 9)
    book.recalculate(LATE)
    assert value(book, "L2") == 90


def test_indirect_follows_a_range_and_a_formula_in_another_sheet(book):
    put(book, "A1", 7, sheet=1)
    put(book, "A5", Formula("A1*2"), sheet=1)
    put(book, "J1", Formula('SUM(INDIRECT("Hoja2!A5:A"&6))'))
    book.recalculate(LATE)
    assert value(book, "J1") == 14
    put(book, "A1", 8, sheet=1)
    book.recalculate(LATE)
    assert value(book, "J1") == 16
    put(book, "A6", 100, sheet=1)
    book.recalculate(LATE)
    assert value(book, "J1") == 116


def test_indirect_recovers_when_its_address_becomes_valid(book):
    put(book, "K1", "nada de nada")
    put(book, "J1", Formula("INDIRECT(K1)"))
    book.recalculate(LATE)
    assert value(book, "J1") == CellError("#REF!")
    put(book, "J2", 3)
    put(book, "K1", "J2")
    book.recalculate(LATE)
    assert value(book, "J1") == 3


def test_indirect_to_itself_is_a_cycle(book):
    put(book, "J1", Formula('INDIRECT("J1")+1'))
    book.recalculate(LATE)
    assert value(book, "J1") == 0
    assert book.load_formulas().circular == {(0, (1, 10))}


def test_range_of_indirect_is_not_announced_when_nothing_changed(book):
    put(book, "J1", Formula('ROW(INDIRECT("A7"))'))
    assert book.recalculate(LATE) == {0: {(1, 10)}}
    assert book.recalculate(LATE) == {}


def test_today_is_the_local_day_and_moves_only_at_midnight(book):
    put(book, "J1", Formula("TODAY()"))
    put(book, "J2", Formula(f'IF(J1>{SERIAL},"vencido","vigente")'))
    put(book, "J3", Formula("A1+1"))
    book.recalculate(LATE)
    assert (value(book, "J1"), value(book, "J2")) == (SERIAL, "vigente")
    assert book.recalculate(LATE + timedelta(minutes=29)) == {}
    assert book.recalculate(LATE + timedelta(minutes=31)) == {0: {(1, 10), (2, 10)}}
    assert (value(book, "J1"), value(book, "J2")) == (SERIAL + 1, "vencido")


def saved_book(path, modified: str) -> OpenWorkbook:
    """
    Un libro con TODAY guardado por Excel el 2 de enero de 2024.

    B1 trae a propósito un valor que el motor no da: no depende del día y debe quedarse.
    """
    cells = (
        f'<c r="A1"><f>TODAY()</f><v>{SERIAL}</v></c>'
        '<c r="B1"><f>1+1</f><v>99</v></c>'
        f'<c r="C1"><f>IF(A1&gt;{SERIAL},1,0)</f><v>0</v></c>'
        '<c r="D1"><f>IF(A1&gt;1,5,6)</f><v>77</v></c>'
    )
    parts = build_parts(Book([f'<sheetData><row r="1">{cells}</row></sheetData>']))
    relation = f'<Relationship Id="rId9" Type="{CORE}" Target="docProps/core.xml"/></Relationships>'
    parts["_rels/.rels"] = parts["_rels/.rels"].replace(b"</Relationships>", relation.encode())
    parts["docProps/core.xml"] = (
        f'{HEAD}<cp:coreProperties xmlns:cp="{PKG}/metadata/core-properties" '
        f'xmlns:dcterms="{DATES}">{modified}</cp:coreProperties>'
    ).encode()
    write_book(path, parts)
    return open_workbook(path)


def test_opening_another_day_updates_only_what_the_date_changes(tmp_path):
    moment = LATE.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    book = saved_book(tmp_path / "hoy.xlsx", f"<dcterms:modified>{moment}</dcterms:modified>")
    assert book.info.saved_at == LATE.astimezone()
    assert book.recalculate(LATE) == {}
    assert book.recalculate(LATE + DAY) == {0: {(1, 1), (1, 3)}}
    results = [value(book, name) for name in ("A1", "B1", "C1", "D1")]
    assert results == [SERIAL + 1, 99, 1, 77]
    # Que pase un día no es una edición: no hay nada que guardar.
    assert not book.has_changes


def test_opening_today_replaces_the_saved_day(tmp_path):
    moment = LATE.astimezone(UTC).isoformat()
    dated = f"<dcterms:modified>{moment}</dcterms:modified>"
    for name, modified in (("con.xlsx", dated), ("sin.xlsx", "")):
        book = saved_book(tmp_path / name, modified)
        assert book.recalculate() == {0: {(1, 1), (1, 3)}}
        assert value(book, "A1") > SERIAL


@pytest.mark.parametrize(
    "modified", ["", "<dcterms:modified>ayer</dcterms:modified>", "<roto>"], ids=str
)
def test_book_without_a_good_date_still_opens(modified, tmp_path):
    book = saved_book(tmp_path / "hoy.xlsx", modified)
    assert book.info.saved_at is None
    book.recalculate(LATE)
    assert value(book, "A1") == SERIAL
