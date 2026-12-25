"""Los ajustes de página quedan en el archivo como los deja Excel."""

from __future__ import annotations

import json
import re
import zipfile
from dataclasses import replace
from xml.etree import ElementTree

import pytest

from domain.printing.page_setup import Margins, PageSettings
from paths import FIXTURES_DIR
from services.ooxml.package import CONTENT_TYPES, Package, Part
from services.ooxml.page_reader import read_page_setup
from services.ooxml.page_writer import with_page_settings
from services.ooxml.sheet_tail import changed_extras, put_extras

BANK = json.loads((FIXTURES_DIR.parent / "excel_page_changes.json").read_text("utf-8"))["cases"]
SHEET, BOOK = "xl/worksheets/sheet1.xml", "xl/workbook.xml"
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RELATIONS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
POINTS_PER_INCH = 72
MARGINS = {"LeftMargin": "left", "RightMargin": "right", "HeaderMargin": "header"}
# Lo que no pone la ventana.
NOT_SETTINGS = {"centered", "protected"}


def sheet_with(parts: list[str], prefix: str = "") -> bytes:
    """Una hoja con esos elementos en su sitio; con prefix, todos lo llevan."""
    head = "".join(part for part in parts if part.startswith("<sheetPr"))
    tail = "".join(part for part in parts if not part.startswith("<sheetPr"))
    text = f"{head}<sheetData><row r='1'/></sheetData>{tail}<drawing r:id='rId2'/>"
    if prefix:
        text = re.sub(r"<(/?)(\w)", rf"<\1{prefix}:\2", text)
    name = f"{prefix}:" if prefix else ""
    space = f"xmlns:{prefix}" if prefix else "xmlns"
    opening = f'<{name}worksheet {space}="{MAIN}" xmlns:r="{RELATIONS}">'
    return f"{opening}{text}</{name}worksheet>".encode()


def package_of(data: bytes) -> Package:
    book = f'<workbook xmlns="{MAIN}"><sheets/></workbook>'.encode()
    kind = "officeDocument"
    relations = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{RELATIONS}/{kind}" Target="{BOOK}"/></Relationships>'
    ).encode()
    parts = {SHEET: data, BOOK: book, "_rels/.rels": relations, CONTENT_TYPES: b"<Types/>"}
    return Package(
        {
            name: Part(raw, (1980, 1, 1, 0, 0, 0), zipfile.ZIP_DEFLATED)
            for name, raw in parts.items()
        }
    )


def settings_of(package: Package) -> PageSettings:
    return read_page_setup(package, SHEET, 0).settings


def changed(package: Package, wanted: PageSettings) -> Package:
    return with_page_settings(package, SHEET, settings_of(package), wanted)


def stepped(package: Package, steps: list[list]) -> Package:
    """Los mismos pasos que se le dieron a Excel, uno por uno."""
    for key, value in steps:
        now = settings_of(package)
        wide, tall = now.fit or (1, 1)
        if key == "Orientation":
            wanted = replace(now, is_landscape=value == 2)
        elif key == "PaperSize":
            wanted = replace(now, paper=value)
        elif key == "Zoom":
            wanted = (
                replace(now, fit=(1, 1)) if value is False else replace(now, fit=None, scale=value)
            )
        elif key == "FitToPagesWide":
            wanted = replace(now, fit=(int(value), tall))
        elif key == "FitToPagesTall":
            wanted = replace(now, fit=(wide, int(value)))
        else:
            side = {MARGINS[key]: value / POINTS_PER_INCH}
            wanted = replace(now, margins=replace(now.margins, **side))
        package = changed(package, wanted)
    return package


def elements(data: bytes) -> list[tuple[str, dict[str, str]]]:
    """Los elementos de la página y las propiedades de la hoja, en su orden."""
    root = ElementTree.fromstring(data)
    names = ("sheetPr", "tabColor", "pageSetUpPr", "pageMargins", "pageSetup")
    found = [(item.tag.rpartition("}")[2], dict(item.attrib)) for item in root.iter()]
    return [item for item in found if item[0] in names]


@pytest.mark.parametrize("name", [name for name in BANK if name not in NOT_SETTINGS])
def test_it_writes_what_excel_writes(name):
    steps = BANK[name]["steps"]
    start = "tab_fit_and_back" if name.startswith("tab") else "nothing"
    done = stepped(
        package_of(sheet_with(BANK[start]["parts"])), [step for step in steps if step[0] != "tab"]
    )
    assert elements(done.parts[SHEET].data) == elements(sheet_with(BANK[name]["parts"]))


@pytest.mark.parametrize("prefix", ["", "x"])
@pytest.mark.parametrize("name", ["nothing", "fit_columns", "tab_then_fit"])
@pytest.mark.parametrize("keeps", [True, False])
def test_only_the_page_changes_and_it_goes_back(prefix, name, keeps):
    parts = BANK[name]["parts"] if keeps else []
    old = package_of(sheet_with(parts, prefix))
    now = settings_of(old)
    wanted = PageSettings(9, True, 60, None if now.fit else (1, 0), Margins(left=0.25))
    new = changed(old, wanted)
    found = settings_of(new)
    # Con el ajuste puesto, la escala no se usa ni se escribe.
    assert replace(found, scale=60) == wanted
    raw = new.parts[SHEET].data
    order = [item.tag.rpartition("}")[2] for item in ElementTree.fromstring(raw)]
    if order[0] == "sheetPr":
        order.pop(0)
    assert order == ["sheetData", "pageMargins", "pageSetup", "drawing"]
    before, after = changed_extras(old, new, SHEET)
    assert put_extras(new, SHEET, before).parts[SHEET].data == old.parts[SHEET].data
    assert put_extras(old, SHEET, after).parts[SHEET].data == raw


def test_nothing_to_change_leaves_the_same_package():
    old = package_of(sheet_with([]))
    assert changed(old, settings_of(old)) is old


def test_a_sheet_without_a_page_gets_it_whole():
    old = package_of(sheet_with([]))
    new = changed(old, replace(settings_of(old), scale=60))
    # Los márgenes que supone Excel si no están, y la orientación, que siempre escribe.
    margins, setup = (dict(attributes) for _, attributes in elements(new.parts[SHEET].data))
    assert {name: float(value) for name, value in margins.items()} == {
        "left": 0.7,
        "right": 0.7,
        "top": 0.75,
        "bottom": 0.75,
        "header": 0.3,
        "footer": 0.3,
    }
    assert setup == {"scale": "60", "orientation": "portrait"}


def test_the_margins_not_touched_keep_their_text():
    text = (
        '<pageMargins left="0.70000" right="1" top="0.75" bottom="0.75" header="0.3" footer="0"/>'
    )
    old = package_of(sheet_with([text]))
    now = settings_of(old)
    new = changed(old, replace(now, margins=replace(now.margins, top=1.0)))
    wanted = text.replace('top="0.75"', 'top="1"').encode()
    assert wanted in new.parts[SHEET].data


def test_the_properties_with_something_else_stay():
    parts = ['<sheetPr codeName="H>1"><pageSetUpPr fitToPage="1" autoPageBreaks="0"/></sheetPr>']
    old = package_of(sheet_with(parts))
    new = changed(old, replace(settings_of(old), fit=None))
    head = b'<sheetPr codeName="H>1"><pageSetUpPr autoPageBreaks="0"/></sheetPr>'
    assert head in new.parts[SHEET].data
