from __future__ import annotations

import pytest

from domain.sheets.destination import (
    DefinedName,
    DestinationError,
    cell_names,
    find_destination,
)
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from paths import FIXTURES_DIR
from services.ooxml.package import read_package
from services.ooxml.workbook_reader import read_defined_names, read_workbook_info
from tests.fixtures.measured import STATUS

PACKAGE = read_package((FIXTURES_DIR / "reading.xlsx").read_bytes())
SHEETS = [info.name for info in read_workbook_info(PACKAGE).sheets]
NAMES = read_defined_names(PACKAGE)
# Excel elige varios rangos a la vez y la suite no.
SEVERAL = {"Doble", "a1;c3"}
# Una combinada se elige entera: de eso se encarga la ventana.
MERGED = {"O7"}
# Excel une los tres; nadie lo escribe así.
CHAINED = {"b5:c9:a1"}


def area_of(address: str) -> tuple[Area, bool]:
    text = address.replace("$", "")
    first, _, last = text.partition(":")
    if first.isdigit():
        return Area(int(first), 1, int(last), MAX_COLUMN), True
    if first.isalpha():
        top, bottom = Area.parse(f"{first}1"), Area.parse(f"{last}1")
        return Area(1, top.left, MAX_ROW, bottom.left), True
    return Area.parse(text), False


@pytest.mark.parametrize("text", [t for t in STATUS["goto"] if t not in SEVERAL | MERGED | CHAINED])
def test_goes_where_excel_goes(text):
    sheet, address, _, _, created = STATUS["goto"][text]
    stayed = (sheet, address) == ("Hoja1", "$A$1")
    if created or stayed:
        with pytest.raises(DestinationError):
            find_destination(text, SHEETS, NAMES, 0)
        return
    found = find_destination(text, SHEETS, NAMES, 0)
    assert (SHEETS[found.sheet], (found.area, found.whole)) == (sheet, area_of(address))


@pytest.mark.parametrize("text", sorted(SEVERAL | CHAINED))
def test_several_ranges_are_refused(text):
    with pytest.raises(DestinationError):
        find_destination(text, SHEETS, NAMES, 0)


def test_a_name_of_the_seen_sheet_wins():
    names = [DefinedName("Meta", "Uno!$A$1"), DefinedName("Meta", "'Lo d''él'!$B$2", 1)]
    sheets = ["Uno", "Lo d'él"]
    assert find_destination("meta", sheets, names, 0).area == Area(1, 1, 1, 1)
    assert find_destination("meta", sheets, names, 1).sheet == 1
    assert find_destination("'lo d''él'!META", sheets, names, 0).area == Area(2, 2, 2, 2)


def test_the_message_names_what_was_written():
    with pytest.raises(DestinationError, match="«Nada» no es una celda"):
        find_destination("Nada", SHEETS, NAMES, 0)
    with pytest.raises(DestinationError, match="«Suma» no lleva a un solo rango"):
        find_destination("suma", SHEETS, NAMES, 0)


def test_excel_names_are_not_offered():
    assert {item.name for item in NAMES} >= {"Total", "Local", "Oculto"}
    assert not [item for item in NAMES if item.name.startswith("_xlnm.")]


def test_only_a_name_for_one_cell_of_that_sheet_is_the_name_of_a_cell():
    names = [
        DefinedName("Celda", "Hoja1!$B$4"),
        DefinedName("Otra", "Hoja1!$B$4"),
        DefinedName("Rango", "Hoja1!$C$1:$C$3"),
        DefinedName("Constante", "3"),
        DefinedName("Lejos", "Hoja2!$D$1"),
        DefinedName("Propio", "Hoja1!$E$1", sheet=0),
        DefinedName("Ajeno", "Hoja1!$F$1", sheet=1),
        DefinedName("Oculto", "Hoja1!$G$1", hidden=True),
    ]
    assert cell_names(["Hoja1", "Hoja2"], names, 0) == {(4, 2): "Celda", (1, 5): "Propio"}
