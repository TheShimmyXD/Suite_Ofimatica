"""Insertar y borrar filas y columnas en el archivo entero, contra lo que dejó Excel."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from domain.sheets.editing import EditError, own_formula
from domain.sheets.references import Area, column_letters
from domain.sheets.shifting import Shift
from services.ooxml.package import CONTENT_TYPES, Package, read_package
from services.ooxml.relations import read_relations
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.structure.lines import shift_package
from services.ooxml.structure.sheets import delete_sheet, insert_sheet
from tests.fixtures.structure_summary import summary
from tests.fixtures.xlsx_package import DOC_REL, SHEET_TYPE

FIXTURES = Path(__file__).parents[1] / "fixtures"
BANK = json.loads((FIXTURES / "excel_structure.json").read_text("utf-8"))
# El resultado de una fórmula lo pone después el motor: aquí se compara solo su texto.
RX_RESULT = re.compile(r"(?<= -> ).*?(?=( \[[^\]]*\])?$)")
RX_WHOLE = re.compile(r"\b([A-Z]+)1:([A-Z]+)1048576\b")
RX_ARRAY = re.compile(r"\{([A-Z]+\d+:[A-Z]+\d+)\}")
CASES = [
    (book, case)
    for book in ("structure", "table", "activex")
    for case in BANK[book]["cases"]
    if " hojas " not in case
]


SHEET_CASES = [
    (book, case)
    for book in ("structure", "table")
    for case in BANK[book]["cases"]
    if " hojas " in case
]


def open_book(name: str) -> Package:
    return read_package((FIXTURES / "xlsx" / f"{name}.xlsx").read_bytes())


def shift_of(case: str) -> tuple[int, Shift]:
    sheet, what, first, count, verb = case.split()
    return int(sheet[-1]) - 1, Shift(int(first), int(count), verb == "borrar", what == "columnas")


def comparable(found: dict[str, str]) -> dict[str, str]:
    """
    Lo que hay en un libro, sin lo que Excel escribe de otra manera aunque nadie lo cambie.

    Se ve comparando el libro de la muestra con el que Excel guarda sin tocarlo ("base").
    """
    kept = {}
    for place, text in found.items():
        # Una regla que nombra otra hoja pasa a la extensión x14.
        place = place.replace("Hoja2 regla x14", "Hoja2 regla expression")
        if place.endswith("cajas de notas") and not text:
            continue
        if "Hoja1 regla x14" in place:
            # El número de una barra que sale de una celda no lo escribe; tiene su prueba aparte.
            text = text.partition(":")[0]
        if "enlace" in place:
            text = text.replace("fuera", "enlace")
        text = RX_WHOLE.sub(r"\1:\2", RX_RESULT.sub("", text).replace("'Hoja1'!", "Hoja1!"))
        kept[place] = text
    # El dibujo de un control solo lo agrega Excel, y lo que da una matriz lo pone el motor.
    kept.pop("Hoja1 dibujo Boton1", None)
    for area in [match[1] for text in kept.values() if (match := RX_ARRAY.search(text))]:
        for row in range(Area.parse(area).top + 1, Area.parse(area).bottom + 1):
            kept.pop(f"Hoja1 {column_letters(Area.parse(area).left)}{row}", None)
    return kept


@pytest.mark.parametrize(("book", "case"), CASES)
def test_the_book_is_left_as_excel_leaves_it(book, case):
    index, shift = shift_of(case)
    changes = BANK[book]["cases"][case]
    if "error" in changes:
        with pytest.raises(EditError):
            shift_package(open_book(book), index, shift)
        return
    wanted = {k: v for k, v in {**BANK[book]["base"], **changes}.items() if v is not None}
    found = summary(shift_package(open_book(book), index, shift))
    assert comparable(found) == comparable(wanted)


@pytest.mark.parametrize(
    ("book", "index", "shift"),
    [(book, *shift_of(case)) for book, case in CASES if "error" not in BANK[book]["cases"][case]],
)
def test_every_part_is_declared_and_every_relation_leads_to_one(book, index, shift):
    """Excel da por dañado un libro que nombra una parte que no está."""
    found = shift_package(open_book(book), index, shift)
    declared = re.findall(r'PartName="/([^"]+)"', found.parts[CONTENT_TYPES].data.decode())
    assert set(declared) <= found.parts.keys()
    for name in found.parts:
        folder, _, file = name.rpartition("_rels/")
        if file.endswith(".rels"):
            links = read_relations(found, folder + file.removesuffix(".rels")).values()
            assert {link.target for link in links if not link.external} <= found.parts.keys()


def test_a_row_inside_a_table_has_its_own_formula():
    """Medido el 2026-12-22: Hoja3 filas 14 1 insertar; la columna está escrita para la 13."""
    found = shift_package(open_book("structure"), 2, Shift(14, 1))
    sheet = read_sheet(found.parts["xl/worksheets/sheet3.xml"].data, [])
    texts = [own_formula(sheet, row, 3).text for row in (13, 14, 15)]
    assert texts == ["Hoja1!B5*B13", "Hoja1!B6*B14", "Hoja1!B6*B15"]


def test_the_formula_of_a_column_still_talks_about_the_first_row():
    """Medido el 2026-12-22: Hoja3 filas 13 1 borrar."""
    found = shift_package(open_book("structure"), 2, Shift(13, 1, deletes=True))
    sheet = read_sheet(found.parts["xl/worksheets/sheet3.xml"].data, [])
    assert own_formula(sheet, 13, 3).text == "Hoja1!B6*B13"
    table = found.parts["xl/tables/table3.xml"].data.decode()
    assert "<calculatedColumnFormula>Hoja1!B5*B13</calculatedColumnFormula>" in table


def test_a_note_box_goes_with_its_cell():
    """Medido el 2026-12-22: Hoja1 filas 1 1 insertar (la segunda nota)."""
    found = shift_package(open_book("structure"), 0, Shift(1, 1))
    text = found.parts["xl/drawings/vmlDrawing1.vml"].data.decode()
    assert "<x:Anchor>4, 15, 11, 2, 6, 15, 15, 2</x:Anchor>" in text


def test_new_columns_of_a_table_have_their_own_number():
    found = shift_package(open_book("table"), 0, Shift(3, 2, by_columns=True))
    text = found.parts["xl/tables/table1.xml"].data.decode()
    ids = re.findall(r'<tableColumn id="(\d+)"', text)
    assert len(ids) == len(set(ids)) == 5
    assert '<tableColumns count="5">' in text


def test_the_saved_calculation_order_goes_away():
    package = open_book("structure")
    chain = f"{SHEET_TYPE}.calcChain+xml"
    for name, old, new in (
        (CONTENT_TYPES, b"</Types>", f'<Override PartName="/xl/calcChain.xml" ContentType="{chain}"/>'),
        ("xl/_rels/workbook.xml.rels", b"</Relationships>",
         f'<Relationship Id="rId99" Type="{DOC_REL}/calcChain" Target="calcChain.xml"/>'),
    ):  # fmt: skip
        part = package.parts[name]
        package.parts[name] = replace(part, data=part.data.replace(old, new.encode() + old))
    package.parts["xl/calcChain.xml"] = replace(part, data=b"<calcChain/>")
    for found in (shift_package(package, 0, Shift(1, 1)), delete_sheet(package, 0)):
        assert "xl/calcChain.xml" not in found.parts
        assert not any(b"calcChain" in part.data for part in found.parts.values())


@pytest.mark.parametrize(("book", "case"), SHEET_CASES)
def test_sheets_come_and_go_as_in_excel(book, case):
    index, act = int(case.split()[2]) - 1, insert_sheet if "insertar" in case else delete_sheet
    found = comparable(summary(act(open_book(book), index)))
    wanted = {**BANK[book]["base"], **BANK[book]["cases"][case]}
    assert found == comparable({k: v for k, v in wanted.items() if v is not None})


@pytest.mark.parametrize("book", ["structure", "table", "activex"])
def test_the_sample_reads_the_same_before_the_change(book):
    """Sin esto, una diferencia de escritura se tomaría por una del cambio."""
    assert comparable(summary(open_book(book))) == comparable(BANK[book]["base"])
