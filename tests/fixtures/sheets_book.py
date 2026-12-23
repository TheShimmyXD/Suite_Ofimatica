"""Libro de cinco hojas para cambiarles nombre, orden, color y visibilidad, y duplicarlas."""

from __future__ import annotations

from tests.fixtures.structured_book import cell, rows_xml
from tests.fixtures.xlsx_package import Book

COUNT = 5
# Lo que Hoja5 calcula de las demás: cada B2 vale 1, 10, 100... y el resultado dice cuáles sumó.
FORMULAS = (
    "SUM(Hoja1:Hoja3!B2)",
    "SUM(Hoja2:Hoja4!B2)",
    "SUM(Hoja2:Hoja3!B2)",
    "SUM(Hoja3:Hoja5!B2)",
    "SUM(Hoja1:Hoja5!B2)",
    "SUM(Hoja4:Hoja5!B2)",
    "Hoja1!B2+'Hoja2'!B2",
    "Varias",
    "Hoja2!Propio+Hoja3!Propio",
    'INDIRECT("Hoja1!B2")',
    '"Hoja1!B2"&amp;Hoja1!B2',
    "SUM(Hoja3!A:A)",
    "Hoja5!B2+B2",
)
NAMES = (
    '<definedName name="_xlnm.Print_Area" localSheetId="1">Hoja2!$A$1:$C$5</definedName>'
    '<definedName name="Propio" localSheetId="1">Hoja2!$B$2</definedName>'
    '<definedName name="Propio" localSheetId="2">Hoja3!$B$2</definedName>'
    '<definedName name="Varias">SUM(Hoja2:Hoja4!$B$2)</definedName>'
)
COLOR = '<sheetPr><tabColor rgb="FFFF0000"/></sheetPr>'


def sheets() -> Book:
    bodies = []
    for number in range(1, COUNT + 1):
        rows = {
            1: [cell("A1", number)],
            2: [cell("B2", 10 ** (number - 1))],
            3: [cell("C3", formula="SUM(Hoja2:Hoja4!B2)+B2")],
        }
        if number == COUNT:
            rows = {
                row: [
                    cell(f"A{row}", formula=text),
                    *([cell("B2", 10 ** (number - 1))] if row == 2 else []),
                ]
                for row, text in enumerate(FORMULAS, 1)
            }
        bodies.append((COLOR if number == 2 else "") + rows_xml(rows, {}))
    return Book(bodies, book_extra=f"<definedNames>{NAMES}</definedNames>")
