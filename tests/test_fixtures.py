"""Los libros de prueba son los del generador, están bien formados y traen lo que dicen."""

from __future__ import annotations

import re
import zipfile
from posixpath import dirname, join, normpath
from xml.etree import ElementTree

import openpyxl
import pytest

from paths import FIXTURES_DIR
from tests.fixtures.build_xlsx import BOOKS
from tests.fixtures.xlsx_package import build_parts

# Lo que distingue a cada libro: parte y texto que debe aparecer en ella.
FEATURES = {
    "cells": ("xl/worksheets/sheet1.xml", b'<f t="shared"'),
    "shapes": ("xl/drawings/drawing1.xml", b"<xdr:sp "),
    "images": ("xl/media/image1.png", b"PNG"),
    "charts": ("xl/charts/chart1.xml", b"<c:barChart>"),
    "conditional_formats": ("xl/worksheets/sheet1.xml", b"<x14:cfRule "),
    "validations": ("xl/worksheets/sheet1.xml", b"<x14:dataValidation "),
    "comments": ("xl/comments1.xml", b"<comment "),
    "activex": ("xl/activeX/activeX1.xml", b"<ax:ocx "),
    "formulas": ("xl/workbook.xml", b"<definedName "),
    "styles": ("xl/styles.xml", b"<gradientFill "),
    "formats": ("xl/styles.xml", b'<protection locked="0"/>'),
    "drawings": ("xl/drawings/drawing1.xml", b"<xdr:grpSp>"),
    "charted": ("xl/charts/chart6.xml", b"<c:doughnutChart>"),
    "sorting": ("xl/worksheets/sheet1.xml", b"Hoja1!B2+Hoja2!B2"),
    "sizes": ("xl/worksheets/sheet1.xml", b'customFormat="1"'),
    "protected": ("xl/worksheets/sheet2.xml", b'algorithmName="SHA-512"'),
    "validated": ("xl/worksheets/sheet2.xml", b'errorStyle="information"'),
    "structure": ("xl/worksheets/sheet3.xml", b'<tableParts count="3">'),
    "table": ("xl/tables/table1.xml", b"<calculatedColumnFormula>"),
    "reading": ("xl/sharedStrings.xml", b"<r><rPr><b/>"),
    "helping": ("xl/tables/table1.xml", b'displayName="Ventas"'),
    "sheets": ("xl/worksheets/sheet5.xml", b"SUM(Hoja2:Hoja4!B2)"),
    "rules": ("xl/worksheets/sheet5.xml", b"<x14:dataBar "),
    "copying": ("xl/worksheets/sheet1.xml", b"$A2+A$2+$A$2"),
    "notes": ("xl/worksheets/sheet1.xml", b"<hyperlink "),
    "printing": ("xl/workbook.xml", b'name="_xlnm.Print_Titles"'),
    "printed_drawings": ("xl/drawings/drawing16.xml", b'fPrintsWithSheet="0"'),
}


def read_parts(name: str) -> dict[str, bytes]:
    with zipfile.ZipFile(FIXTURES_DIR / f"{name}.xlsx") as book:
        return {item: book.read(item) for item in book.namelist()}


# Los que no llaman Hoja1 a su primera hoja.
NAMED = {
    "printing": "plain",
    "printed_drawings": "used_exact",
    "validated": "Valores",
    "rules": "Comparar",
    "protected": "Cerrada",
}


@pytest.mark.parametrize("name", BOOKS)
def test_saved_book_matches_generator(name):
    assert read_parts(name) == build_parts(BOOKS[name]())


@pytest.mark.parametrize("name", BOOKS)
def test_book_has_its_feature(name):
    part, text = FEATURES[name]
    assert text in read_parts(name)[part]


@pytest.mark.parametrize("name", BOOKS)
def test_xml_is_well_formed_and_links_exist(name):
    parts = read_parts(name)
    for part, data in parts.items():
        if part.endswith((".xml", ".rels", ".vml")):
            ElementTree.fromstring(data)
        if part.endswith(".rels"):
            base = dirname(dirname(part))
            # Un enlace a otro libro apunta fuera del zip.
            for target in re.findall(r'Target="([^"]+)"/>', data.decode("utf-8")):
                assert normpath(join(base, target)) in parts


@pytest.mark.parametrize("name", BOOKS)
def test_book_has_no_author_data(name):
    assert not [part for part in read_parts(name) if part.startswith("docProps/")]


# openpyxl avisa de que no conoce las extensiones x14: es lo esperado.
@pytest.mark.filterwarnings("ignore:.*extension is not supported:UserWarning")
@pytest.mark.parametrize("name", BOOKS)
def test_openpyxl_opens_book(name):
    assert openpyxl.load_workbook(FIXTURES_DIR / f"{name}.xlsx").sheetnames[0] == NAMED.get(
        name, "Hoja1"
    )
