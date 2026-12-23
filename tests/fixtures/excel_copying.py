"""
Qué deja el Excel 2024 del autor al copiar, cortar, pegar y rellenar.

BOOKS son los casos sobre cada fixture, un libro por caso, con sus pasos unidos por ` ;; `:
  `A2:B3 > A20`                    copiar y pegar (en otra hoja, `Hoja2!F2`)
  `A2:B3 > A20 > valores`          pegado especial: valores, formulas, formatos; más trasponer
  `A2:B3 x A20`                    cortar y pegar
  `A2:B3 rellena A2:B8`            arrastrar el controlador hasta esa área; más copia o serie
  `A2:B5 abajo`, `A2:B5 derecha`   Ctrl+D y Ctrl+J
  `A2 = 5`, `J2:J5 = {A2:A5*2}`    escribir antes, un valor o una matriz
  `A1:B5 filtra >15`               filtrar por la primera columna
SEEDS son los rellenos de una serie: por nombre, lo que hay escrito y el formato de cada celda.
El banco (excel_copying.json) lo escribe Agente_Suite_Ofimatica/juez/copiar.py.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict

from domain.sheets.cells import Sheet
from domain.sheets.editing import own_formula
from domain.sheets.references import column_letters
from domain.sheets.styles import CellStyle
from paths import ROOT
from services.ooxml.package import Package
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.workbook_reader import read_shared_strings, read_workbook_info
from tests.fixtures.excel_formats import flat_look
from tests.fixtures.sheets_summary import sheets_summary

BANK = ROOT / "tests" / "fixtures" / "excel_copying.json"

_COPIES = [
    "B2 > B8", "B2 > C8", "B2 > A8", "B2 > XFD1048576", "C2 > C1", "C2 > D9", "C2:E5 > F9", "C2:E5 > C1", "C3 > C1",
    "C5 > D1", "C5 > D20", "D3 > E9", "A1:E5 > A20", "A1:E5 > Hoja2!F10", "D2 > Hoja2!D9", "Hoja2!A1:B5 > J10",
    "Hoja2!B5 > J10", "A2:B3 > A20:B25", "A2:B3 > A20:C25", "A2:B3 > A20:D23", "A2:B3 > A20:A25", "A2:B3 > A20:B22",
    "A2:B3 > A20:D21", "A2:B3 > A20:A21", "A2 > J2:K4", "A2:A4 > A3", "A2:B3 > B3", "F10:F11 > A2", "D10 > J10",
    "D11 > J10", "B10 > J10:J11", "A2:B2 > J2 ;; J2 = 5", "2:2 > 30:30", "2:3 > 30:30", "B:B > J:J", "A10:A13 > F10",
    "A2 > F10:F13", "A1:B5 filtra >15 ;; A1:B5 > J20", "A1:B5 filtra >15 ;; A2:B5 > J1", "G6 > J10",
    "G2:H3 > J10", "G2:H3 > J10:M13", "G2 > J10", "G5 > G2", "A2 > G2", "A2 > H3", "A2:B3 > G2", "A2:A4 > G2", "A2:B2 > G2",
    "F1:H4 > J10", "G2:H3 > G5", "G2:H3 > H3", "A2:B3 > H3", "G2:H3 > A2", "J20:K21 > G2",
]  # fmt: skip
_SPECIAL = [
    *(f"B1:C3 > J10 > {kind}{turn}" for kind in ("todo", "valores", "formulas", "formatos") for turn in ("", " trasponer")
      if kind + turn != "todo"),
    "A1:E5 > J10 > trasponer", "A1:E5 > Hoja2!F10 > trasponer", "C5 > J10 > trasponer", "A2:A5 > J10:M13 > trasponer",
    "A2:A5 > J10:Q10 > trasponer", "D10 > J10 > valores", "D10 > J10 > formulas", "D10 > J10 > formatos", "D11 > J10 > valores",
    "G2:H3 > J10 > valores", "G2:H3 > J10 > formulas", "G2:H3 > J10 > formatos", "G2:H3 > J10 > trasponer",
    "F1:H4 > J10 > trasponer", "A2 > G2 > valores", "A2 > G2 > formulas", "A2 > G2 > formatos", "A2:B3 > G2 > valores",
    "A2:B3 > G2 > formatos", "A2 > B2:B5 > formatos", "B2 > A2:A3 > formatos", "F10 > A2 > valores", "F10 > A2 > formulas",
    "F10 > A2 > formatos", "B2 > A2 > valores", "E3 > J10 > valores", "A2:B3 > A20:B25 > valores", "2:2 > 30:30 > formatos",
    "B:B > J:J > formatos", "B2 > A8 > formulas", "D10 > A2 > formatos", "A2 > D10 > formatos",
]  # fmt: skip
_CUTS = [
    "A2 x A8", "A2 x J2", "A2:A5 x J2", "A2:B3 x J2", "A2:A3 x J2", "B2:B5 x J2", "A2:B5 x Hoja2!F2", "A1:E5 x J1", "B2 x Hoja2!F2",
    "D2 x Hoja2!F2", "D3 x Hoja2!F2", "D4 x Hoja2!F2", "C5 x Hoja2!F2", "Hoja2!B2 x J2", "Hoja2!B2:C5 x J2", "Hoja2!A1 x J2",
    "A5 x A8", "A5 x A4", "A5 x B5", "A5 x A3", "A5 x A2", "A2 x A1", "A2 x A3", "A2 x A4", "A2 x A5", "A2 x A7", "A2:A3 x A8", "A4:A5 x A10",
    "A4:A5 x A3", "A4:A5 x A5", "A5 x Hoja2!F5", "A2:A5 x A3", "A2:A4 x A3", "A2:A3 x A1", "A3 x A8", "A3 x A5", "A3:A5 x A2", "B2:B5 x D2",
    "B2:B5 x A2", "B2:B5 x C2", "A2:A5 x B2", "A2:B2 x A8", "A5:B5 x A8", "A5:B5 x A4", "J1 x A3", "J1 x A5", "J1 x A2", "J1:J4 x A2", "J1:K4 x A2",
    "J1:K2 x A2", "Hoja2!J1 x A2", "Hoja2!J1:K4 x A2", "Hoja2!B2 x A5", "G2:H3 x J10", "G2 x J10", "A2 x G2", "A2 x H3", "A2:B3 x G2", "G2:H3 x G3", "G5 x G2",
    "D10:D11 x J10", "A10:A13 x F10", "A2:B3 x A20:B25", "A2:B3 x J2:J3", "2:2 x 30:30", "B:B x J:J", "A:A x J:J", "A2 x A2",
    "J2:J5 = {A2:A5*2} ;; J2:J5 x L2", "J2:J5 = {A2:A5*2} ;; J2:J3 x L2", "J2:J5 = {A2:A5*2} ;; A2:A5 x L2",
    "J2 = =SUM($A$2:$A$5) ;; A5 x A8", "J2 = =A2:A5 A4:B4 ;; A4 x A8", "J2 = =SUM(A2:A5,A5) ;; A5 x A8",
    "J2 = =SUM(Hoja1!A2:Hoja1!A5) ;; A5 x A8", "J2 = =COLUMNS(A1:E1) ;; E1 x H1", "J2 = =COLUMNS(A1:E1) ;; A1 x H1",
]  # fmt: skip
_ARRAYS = [
    f"J2:J5 = {{A2:A5*2}} ;; {step}"
    for step in ("J2:J5 > L2", "J2:J5 > L3:L10", "J2 > L2", "J2:J3 > L2", "A2 > J3", "A2:A5 > J2", "A2:A5 > J1", "J2:J5 > L2 > valores",
                 "J2:J5 > L2 > trasponer", "J2:J5 > L2 > formulas", "J2:J5 rellena J2:K5", "J2:J5 rellena J2:J9", "J3 > L2 > formulas")
] + ["J2 = {SUM(A2:A5*2)} ;; J2 > L3", "J2 = {SUM(A2:A5*2)} ;; J2 rellena J2:J4", "J2 = {SUM(A2:A5*2)} ;; J2 > K3:K4"]  # fmt: skip
_FILLS = [
    "B2 rellena B2:B8", "C2:E2 rellena C2:E8", "C2:C5 rellena C2:F5", "B2:B5 rellena A2:B5", "C5 rellena C3:C5", "A2:B3 rellena A2:B9",
    "A2:B3 rellena A2:B9 copia", "A2:B3 rellena A2:B9 serie", "A2:B3 rellena A2:B9 formatos", "A2:B3 rellena A2:B9 sinformato",
    "A1:E1 rellena A1:H1", "G2:H3 rellena G2:H9", "G2:H3 rellena G2:H8", "G2:H3 rellena G2:L3", "A2:A4 rellena G2:H3", "A2:D2 rellena A2:D4",
    "D10 rellena D10:D12", "D11 rellena D11:D13", "A10:A13 rellena A10:A20", "A10:A11 rellena A10:A16", "B10 rellena B10:B13", "G6 rellena G6:G8",
    "F10 rellena A10:F10", "A2:A5 rellena A2:B5", "A2:C2 rellena A2:C5", "A2:E5 abajo", "A2:E5 derecha", "B3 abajo", "B3 derecha", "A2:A3 abajo",
    "G2:H9 abajo", "A9:A13 abajo", "B1:B5 filtra >15 ;; A2:A5 abajo", "A2:E2 derecha", "D9:D12 abajo", "A1 abajo", "A2 derecha",
]  # fmt: skip
# Lo que quedó en duda tras la primera tanda.
_DOUBTS = [
    "J2 = 1 ;; K2 = 2 ;; J2:K2 rellena J2:K4", "J2 = 1 ;; K2 = a ;; J2:K2 rellena J2:K4", "J2 = 1 ;; J2:K2 rellena J2:K4", "J2 = 1 ;; K2 = =A2 ;; J2:K2 rellena J2:K4",
    "J2 = 1 ;; J3 = a ;; J2:J3 rellena J2:L3", "J2 = 1 ;; J3 = 2 ;; J2:J3 rellena J2:L3", "J2 = Item 1 ;; K2 = 5 ;; J2:K2 rellena J2:K4", "J2 = 1 ;; K2 = 2 ;; L2 = a ;; J2:L2 rellena J2:L4",
    "J2 = 1 ;; K2 = 2 ;; J2:K2 rellena J2:K4 serie", "J2 = 1 ;; K2 = VERDADERO ;; J2:K2 rellena J2:K4", "J2 = 1 ;; K2 = lunes ;; J2:K2 rellena J2:K4", "A10:B10 rellena A10:B12",
    "A2:A3 x A5", "A2 x A6", "A5 x A1", "A2 x Hoja2!F5", "A2:A3 x Hoja2!F5", "B2:B5 x Hoja2!F2", "A3:A5 x A1", "A2:A4 x A5",
    "A1:A5 filtra >25 ;; J1 = 5 ;; J1:J5 abajo", "A1:A5 filtra >25 ;; J1 = 5 ;; J1 rellena J1:J5", "A1:A5 filtra >25 ;; A10:A11 > J1", "A1:A5 filtra >25 ;; A4:A5 x J1", "A1:A5 filtra >25 ;; A10 > J1:J5",
    "A1:A5 filtra >25 ;; A1:B5 x J20", "A1:A5 filtra >25 ;; A1:B5 > J20 > formulas", "A1:A5 filtra >25 ;; J1:J5 = 7",
    "J2 = =SUM(A:A) ;; J2 > L5 > trasponer", "J2 = =A2+$A2+A$2 ;; J2 > L5 > trasponer", "J2 = =SUM(A2:$A$5) ;; J2 > L5 > trasponer", "J2 = =SUM($A2:$A5) ;; A2:J5 > L5 > trasponer", "J2 = =SUM(H1:J1) ;; H2:J5 > L5 > trasponer",
]  # fmt: skip
# Tamaños, combinadas a medias y filas ocultas, medidos al programar el pegado.
_PLACES = [
    "A1:A5 filtra >25 ;; A10:A13 > J20", "A1:A5 filtra >25 ;; A1:A13 > J20", "A1:A5 filtra >25 ;; A10:B10 > J1:K5",
    "A1:A5 filtra >25 ;; A10:A11 > J1:J4", "G2:H3 > A2 > valores", "G2:H3 > A2 > formulas", "G2:H3 > A2 > formatos",
    "A2:B3 > F2", "A2:C4 > F1", "A2:B3 > F2 > valores", "A2:B3 > F2 > formatos", "A2:C4 > F1 > valores", "A2:A3 > G2",
    "G2:H3 > J10:J11", "A2:B2 > G2 > valores", "J20:K21 > G2 > valores", "A2:A5 > J30:J31", "D10 > A2 > valores", "D10 > A2 > formulas",
    "G30 = 5 ;; 2:2 > 30:30", "2:2 > 30:30 > valores", "G30 = 5 ;; 2:2 > 30:30 > formatos", "G:G > J:J", "G2:H2 > J10", "F2:G3 > J10",
    "G2:H2 > J10 > valores", "J11 = 5 ;; F1:G2 > J10", "A2:B3 > A20:D20", "G2:H2 > J10 > trasponer", "F1:G3 > J10 > trasponer",
]  # fmt: skip
_TABLE = [
    "D4 > H4", "D4 > H10", "D4:D7 > H4", "C4:D5 > H4", "D4 rellena D4:F4", "C10 rellena C10:D10", "C5 > C6", "J1:J2 > C5", "D4 > Hoja2!D4", "B3 > J3", "B3:D8 > J3",
    "C8 > J3", "C5 x J5", "J5 x C5", "D5 x J5", "C4:C7 x J4", "B3:D8 x J3", "B4:D4 x J4", "B3 x J3", "Hoja2!A1:A5 rellena Hoja2!A1:B5", "Hoja2!A1 > Hoja2!B1",
]  # fmt: skip
# Combinadas, filtros y una sola fila elegida, medidos al programar el relleno.
_LINES = [
    "A3:E3 abajo", "B2:B5 derecha", "G2:H3 abajo", "G2:H3 derecha", "G2:H8 abajo", "F1:H4 abajo", "F1:H1 rellena F1:H4",
    "J2 = 5 ;; J2:J3 rellena G2:J3", "F2 = 5 ;; F2 rellena F2:G2", "F2 = 5 ;; F2:F3 rellena F2:H3", "A1:A5 filtra >25 ;; B1:B5 derecha",
    "A1:A5 filtra >25 ;; A2:C5 derecha", "A1:A5 filtra >25 ;; B2:B5 abajo", "A1:A5 filtra >25 ;; B4 abajo", "J2:J5 = {A2:A5*2} ;; J1:J5 abajo",
    "J2:J5 = {A2:A5*2} ;; J1:J3 abajo", "J2:J5 = {A2:A5*2} ;; J2:J7 abajo", "J2:J5 = {A2:A5*2} ;; J1 rellena J1:J5", "2:2 rellena 2:4", "2:4 abajo",
    "B:B rellena B:D", "A2:B5 rellena A2:B3", "A2:B5 rellena A2:A5", "A2:B3 rellena A2:B4", "A2:B5 rellena A1:B5", "A2 rellena A2:B2 copia",
    "A1:A5 filtra >25 ;; A2:A5 abajo",
]  # fmt: skip
# Las columnas de una tabla al rellenar hacia un lado.
_COLUMNS = [
    "Hoja2!J1 = =SUM(Tabla1[[Item]:[Monto]]) ;; Hoja2!J1 rellena Hoja2!J1:L1",
    "Hoja2!J1 = =SUM(Tabla1[[Monto]:[Monto]]) ;; Hoja2!J1 rellena Hoja2!J1:L1", "Hoja2!J1 = =SUM(Tabla1[Monto]) ;; Hoja2!J1 rellena Hoja2!J1:J3",
    "Hoja2!J1 = =SUM(Tabla1[Monto]) ;; Hoja2!J1 rellena Hoja2!G1:J1", "Hoja2!J1 = =SUM(Tabla1[Monto]) ;; Hoja2!J1 rellena Hoja2!J1:O1 copia",
    "Hoja2!J1 = =SUM(Tabla1[Monto]) ;; Hoja2!J1:L1 derecha", "Hoja2!J1 = =SUM(Tabla1[[#All],[Monto]]) ;; Hoja2!J1 rellena Hoja2!J1:L1",
    "Hoja2!J1 = =SUM(Tabla1[[#All],[Item]:[Monto]]) ;; Hoja2!J1 rellena Hoja2!J1:L1", "D4 rellena D4:F4 copia", "D4:F4 derecha", "C8 rellena C8:D8",
    "D8 derecha",
]  # fmt: skip
_COLUMNS += [
    "Hoja2!J1 = =SUM(Tabla1[Monto]) ;; Hoja2!K1 = =SUM(Tabla1[Item]) ;; Hoja2!J1:K1 rellena Hoja2!J1:N1",
    "Hoja2!J1 = =SUM(Tabla1[Monto]) ;; Hoja2!K1 = =SUM(Tabla1[Item]) ;; Hoja2!J1:K1 rellena Hoja2!G1:K1",
]  # fmt: skip
_LINES += ["A1:A5 filtra >25 ;; B4:B5 derecha"]
# Cortes sobre reglas, validaciones, notas, enlaces, combinadas y tablas, medidos al programarlos.
_MOVED = [
    "B3 x J3", "B3 x B2", "B2 x B5", "B3 x A8", "D3 x A3", "D3 x A5", "D11 x A3", "J1 x B2", "J1 x B3", "D3 x B2", "A10 x A3", "A5 x B2", "B5 x A3",
    "J1:J2 x B2", "J1:K1 x A3", "Hoja2!B2:C5 x A2", "Hoja2!B2 x A3", "A2:A4 x G2", "A2:B2 x G2", "A2:A3 x G2", "A2:B3 x F2", "A2:C4 x F1",
    "D11 x D10", "A2 x D11", "J1 x D11", "J1:J2 x D10", "G6 x J10", "G6 x A2", "A2 x G6", "A5:B5 x Hoja2!F5", "10:10 x 30:30", "A:A x B:B",
    "D10 x A2", "A1:H6 x A3",
]  # fmt: skip
_MOVED_PARTS = [
    "B6 x D12", "D12 x B6", "B2:C6 x Hoja2!J20", "B6 x Hoja2!J20", "J1 x B6", "J1:J2 x B6", "B4 x J20", "C4 x C9", "C9 x J9", "B2:C6 x B4",
    "J1 x B17", "Hoja2!J1:J2 x B6", "Hoja2!J1 x B6", "Hoja2!A1:A2 x B4", "Hoja2!C1 x B6", "D:D x J:J", "6:6 x 30:30", "F20 = 5 ;; F20 x J20",
    "J20 = 5 ;; J20 x F20", "D5 x J5", "D4:D9 x J4", "D4:D6 x J4", "E4 x E12", "A1:C1 x A20", "B3:D9 x J3", "B3:D9 x Hoja2!J3", "B22:B24 x J22",
    "B4:B9 x C4",
]  # fmt: skip
_MOVED_TABLES = [
    "C5 x B5", "B8:D8 x J8", "J3:L8 x B3", "J5 x B3", "B3:D7 x J3", "B2:E9 x J2", "B3:D8 x Hoja2!J3", "B3:D8 x C4", "B3:D8 x B5", "D3 x D12",
    "J8 x C8",
]  # fmt: skip
# Reglas, validaciones, notas y enlaces al pegar y rellenar, medidos al programarlos.
_CARRIED = [
    "A3:A5 > A4", "A5 > A6", "A2 > J2 ;; A2 > J3", "A2 > J2 ;; J2 > J3", "B2 > Hoja2!J2 ;; B3 > Hoja2!J3", "D10 > D11", "J1 > D11",
    "D11 > J10 > formatos", "D11 > J10 > formulas", "D10:D11 > Hoja2!J1", "D11 > A1:B3", "J1 > B2", "J1 > A3", "Hoja2!J1 > A3",
    "A2:B5 > A2 > formatos", "J1 > G2:H3", "D11 > G2", "A2 > D11 > valores", "A2 > B2", "A2 > B2:B5", "A2:A5 > B2", "A5 > A7", "A5 > A6 > formatos",
    "A2:A5 > A6", "A2 > A1", "A4 > A6:A9", "A2:E2 > A6", "A3 > B3:B9", "A2:A5 > B2 > formatos", "A2:A5 > A7", "A5 > A5:A8", "A2:A5 > A3:B6",
    "A5 > A6:B6", "A2 > J2:J5 ;; J2 > K2:K5", "A2 > J2:J5 ;; J3 > J8", "D11 rellena D11:D12 sinformato", "D11 rellena D11:D12 formatos",
    "Hoja2!J1 > B2", "Hoja2!J1 > D11", "A2 > Hoja2!J1 ;; Hoja2!J5 > B2", "A2 > Hoja2!J1 ;; Hoja2!J5 > A3", "A5 > A6 > trasponer",
    "A5 > J1 ;; J1 > A6", "A2 > Hoja2!A9 ;; A3 > Hoja2!A10",
]  # fmt: skip
# Hacia atrás, y con lo elegido que no cabe entero.
_CARRIED += [
    "B2:B5 rellena B1:B5", "B2:C2 rellena A2:C2", "D10:D11 rellena D9:D11", "D10:D11 rellena D7:D11", "D11:D12 rellena D10:D12",
    "B10:B11 rellena B9:B11", "B3:B5 rellena B1:B5", "B3:B4 rellena B1:B4", "A5:A6 rellena A4:A6", "A5:A7 rellena A2:A7", "A5:A7 rellena A4:A7",
]  # fmt: skip
_CARRIED_PARTS = [
    "D4:D9 > J4", "D4:D9 > J4 > formatos", "D4 > J4", "D4:D6 rellena D4:F6", "D4:D9 rellena D4:E9", "D4 > D5", "J1 > D5", "D4:D9 > Hoja2!J4",
    "B6 > J20", "B6 > J20 > formatos", "B6 > J20 > formulas", "B6 rellena B6:B8", "B6 abajo", "J1 > B6", "J1 > B6 > valores",
    "J1 rellena J1:J2 ;; B5:B6 abajo", "B6 > Hoja2!J20", "B6 > J20:J22", "B6 > D12", "D12 > B4", "D4 > E4:E9", "D4:D9 > E4", "D9 > D10",
    "D4:D9 > D10",
]  # fmt: skip
_CARRIED_RULES = [
    "Repetidos!A1:A8 > Repetidos!P1", "Repetidos!A1:A2 rellena Repetidos!A1:A12", "Repetidos!J1 > Repetidos!J9", "Formulas!U1 > Formulas!U10",
    "Formulas!U1 > Otra!C1", "Aspecto!B2:D6 > Aspecto!B40", "Barras!A1:B3 > Barras!A20", "Barras!A1 > Otra!C1",
]  # fmt: skip
_OTHERS = {
    "structure": [
        "B2 > J20",
        "B2:C6 > J20",
        "B2:C6 x J20",
        "B2:C6 > J20 > formatos",
        "B2:C6 > J20 > valores",
        *_MOVED_PARTS,
        *_CARRIED_PARTS,
    ],
    "rules": _CARRIED_RULES,
}
BOOKS: dict[str, list[str]] = {
    "copying": [
        *_COPIES,
        *_SPECIAL,
        *_CUTS,
        *_ARRAYS,
        *_FILLS,
        *_DOUBTS,
        *_PLACES,
        *_LINES,
        *_MOVED,
        *_CARRIED,
    ],
    "table": [*_TABLE, *_COLUMNS, *_MOVED_TABLES],
    **_OTHERS,
}

_DATE, _HOUR, _MOMENT = "dd/mm/yyyy", "hh:mm", "dd/mm/yyyy hh:mm"
# 46052 es el 30 de enero de 2026.
_PLAIN: dict[str, list[object]] = {
    "1": [1], "1 2": [1, 2], "1 3": [1, 3], "5 3": [5, 3], "1 2 4": [1, 2, 4], "2 4 8": [2, 4, 8], "1.5 2": [1.5, 2], "10 10": [10, 10], "0.1 0.2": [0.1, 0.2],
    "1 _ 3": [1, None, 3], "1 _": [1, None], "_ 1": [None, 1], "1 2 _": [1, 2, None], "1 2 _ 4": [1, 2, None, 4], "3 1 2 9": [3, 1, 2, 9], "1e15": [1e15, 2e15],
    "a": ["a"], "a b": ["a", "b"], "a 1": ["a", 1], "a 1 2": ["a", 1, 2], "1 a": [1, "a"], "1 a 2 b": [1, "a", 2, "b"], "1 2 a": [1, 2, "a"], "1 2 a 5": [1, 2, "a", 5],
    "1 2 a 5 7": [1, 2, "a", 5, 7], "1 a b": [1, "a", "b"], "1 VERDADERO": [1, True], "VERDADERO": [True], "VERDADERO FALSO": [True, False],
    "Item 1": ["Item 1"], "Item 1 Item 3": ["Item 1", "Item 3"], "Item 1 Item 2 Item 5": ["Item 1", "Item 2", "Item 5"], "Item1": ["Item1"], "1 item": ["1 item"], "1item": ["1item"],
    "Item 09": ["Item 09"], "Item 099": ["Item 099"], "Item 1 a": ["Item 1 a"], "a1b2": ["a1b2"], "Item 1 otro": ["Item 1", "otro"], "Item 1 Otro 5": ["Item 1", "Otro 5"], "Item 1 item 2": ["Item 1", "item 2"],
    "Item 3 Item 1": ["Item 3", "Item 1"], "Item 1 5": ["Item 1", 5], "1 kg 2 lb": ["1 kg", "2 lb"], "1 a 2 a": ["1 a", "2 a"], "01 a": ["01 a"], "Item -1": ["Item -1"], "Item 1.5": ["Item 1.5"],
    "Item 1.": ["Item 1."], "Item 1)": ["Item 1)"], "(1)": ["(1)"], "1)": ["1)"], "1.": ["1."], "1.1": ["'1.1"], "'5": ["'5"], "'5 '7": ["'5", "'7"], "Item 0": ["Item 0"], "Item 9999999999": ["Item 9999999999"],
    "Item 99999999999999999": ["Item 99999999999999999"], "Item  1": ["Item  1"], "Item 1 ": ["Item 1 "], "1 a 1": ["1 a 1"], "Item 1/2": ["Item 1/2"], "1o": ["1o"], "1er": ["1er"], "1st": ["1st"], "1ro x": ["1ro x"], "1\u00aa": ["1\u00aa"], "1\u00ba": ["1\u00ba"], "1\u00b0 x": ["1\u00b0 x"],
    "Q1": ["Q1"], "Q4": ["Q4"], "Q5": ["Q5"], "Q 1": ["Q 1"], "Q1 2025": ["Q1 2025"], "Qtr 1": ["Qtr 1"], "Quarter 3": ["Quarter 3"], "T1": ["T1"], "T4": ["T4"], "T4 2025": ["T4 2025"], "Trim 1": ["Trim 1"], "Trim 4": ["Trim 4"], "Trimestre 4": ["Trimestre 4"], "trimestre 4": ["trimestre 4"],
    "1er trimestre": ["1er trimestre"], "4 trimestre": ["4 trimestre"], "4to trimestre": ["4to trimestre"], "4 trim": ["4 trim"], "4T": ["4T"], "4T 2025": ["4T 2025"], "Q1 Q3": ["Q1", "Q3"], "T1 T3": ["T1", "T3"], "S1": ["S1"], "Semestre 2": ["Semestre 2"],
    "lunes": ["lunes"], "Lunes": ["Lunes"], "LUNES": ["LUNES"], "lUnes": ["lUnes"], "lun": ["lun"], "Lun": ["Lun"], "lun.": ["lun."], "L": ["L"], "enero": ["enero"], "Enero": ["Enero"], "ENERO": ["ENERO"], "ene": ["ene"], "Ene": ["Ene"], "ENE": ["ENE"], "ene.": ["ene."],
    "enero marzo": ["enero", "marzo"], "marzo enero": ["marzo", "enero"], "enero febrero abril": ["enero", "febrero", "abril"], "lunes miercoles": ["lunes", "miércoles"], "miercoles": ["miercoles"], "miércoles": ["miércoles"], "mié": ["mié"], "mie": ["mie"], "sábado": ["sábado"], "sabado": ["sabado"],
    "lunes a": ["lunes", "a"], "lunes 5": ["lunes", 5], "lunes enero": ["lunes", "enero"], "lunes Martes": ["lunes", "Martes"], "lunes lunes": ["lunes", "lunes"], "Monday": ["Monday"], "Jan": ["Jan"], "January": ["January"], "septiembre": ["septiembre"], "setiembre": ["setiembre"], "sep": ["sep"], "sept": ["sept"], "may": ["may"], "mayo": ["mayo"], "dic": ["dic"],
    "enero 2026": ["enero 2026"], "enero-2026": ["enero-2026"], "lunes 1": ["lunes 1"], "lunes ": ["lunes "], "lunes _": ["lunes", None], "enero _ marzo": ["enero", None, "marzo"], "Item 1 _ Item 3": ["Item 1", None, "Item 3"],
    "=A10*2": ["=A10*2"], "=A10 5": ["=A10", 5], "=A10 =A12": ["=A10", "=A12"], "=A10 5 7": ["=A10", 5, 7], "a =A10": ["a", "=A10"], "1 =A10 3": [1, "=A10", 3], "=$A10+A$10+$A$10": ["=$A10+A$10+$A$10"], "=A2": ["=A2"], "=SUM(A$10:A10)": ["=SUM(A$10:A10)"], "=NA()": ["=NA()"],
    "error": ["#N/A"], "error 1": ["#N/A", 1],
    **{text: [text] for text in (
        "mar", "Mar", "mar.", "MAR", "Feb", "Dec", "monday", "MONDAY", "Mon", "May", "Sun", "Sept", "Aug", "ago.", "Dom", "1 x", "01 x", "007 x", "Item 999999999", "Item 2147483646", "Item 2147483647", "Item 4294967295", "Item 0000000001",
        "1ra", "2do", "3er", "3ro", "8vo", "9no", "10mo", "11vo", "19no", "20mo", "2da", "21er", "1ER", "1er x 5", "2nd", "1a x", "100to", "T5", "T0", "t1", "T 1", "T01", "T1 x", "TRIM 1", "Trim. 1", "Trim1", "Trimestre1", "trimestre 1 2025", "1T 2025", "1t 2025", "4T25", "4T/2025", "4T-2025",
        "1 T 2025", "1er trimestre 2025", "4 trimestre 2025", "1 trimestres", "5 trimestre", "1er trim", "4 TRIM", "A1", "X-009", "Semana 1 de 5", "Item 1,5", "Item #1", "9 x", "0 x", "-1 x", "1.5 x", "1,5 x", "1-x", "1/x", "2026-01", "Item 1\n")},
    **{" ".join(texts): texts for texts in (
        ["1 x", "3 x"], ["3 x", "1 x"], ["1 x", "3 y"], ["Item 1", "Item 3", "Item 5"], ["Item 1", "Item 02"], ["Item 09", "Item 10"], ["1er", "3er"], ["1er", "2do"], ["T1", "T2"], ["T1", "T2", "T3"], ["T1", "T4"], ["T4", "T3"], ["1T 2025", "2T 2025"], ["1T 2025", "1T 2026"], ["1 trim", "3 trim"], ["Trim 1", "Trim 2"],
        ["diciembre", "enero"], ["enero", "febrero", "marzo"], ["enero", "ene"], ["lunes", "Lunes"], ["ene", "abr", "jul", "oct"], ["mar", "mié"], ["mar", "abr"], ["lunes", "lun."], ["ITEM 1", "Item 2"], ["Item 1", "Item 1"], ["Mon", "Wed"], ["Item 1", "Item1"], ["1 x", "x 1"])},
    "1 2 lunes": [1, 2, "lunes"], "1 fecha": [1, "=TODAY()"], "1 1 2": [1, 1, 2], "-1 -2": [-1, -2], "1 2 3 _ _": [1, 2, 3, None, None], "1 _ _ 4": [1, None, None, 4], "1 _ 2 _ 4": [1, None, 2, None, 4], "a _ 1 2": ["a", None, 1, 2], "1 _ a": [1, None, "a"],
    **{" ".join(texts): texts for texts in (["lun", "mar"], ["lun", "mar", "mié"], ["enero."], ["lunes."], ["Item 10"], ["1 x 5"], ["T1", "T1"], ["enero", "agosto"])},
}  # fmt: skip
_DATED: dict[str, tuple[str, list[object]]] = {
    "30 ene": (_DATE, [46052]), "15 ene 15 feb": (_DATE, [46037, 46068]), "31 ene 28 feb": (_DATE, [46053, 46081]), "31 ene 28 feb 31 mar": (_DATE, [46053, 46081, 46112]), "30 ene 28 feb": (_DATE, [46052, 46081]), "31 ene 31 mar": (_DATE, [46053, 46112]),
    "15 ene 15 abr": (_DATE, [46037, 46127]), "15 feb 15 ene": (_DATE, [46068, 46037]), "1 ene 2025 1 ene 2026": (_DATE, [45658, 46023]), "29 feb 2024 28 feb 2025": (_DATE, [45351, 45716]), "29 feb 2024": (_DATE, [45351]), "5 ene 12 ene": (_DATE, [46027, 46034]), "1 ene 3 ene": (_DATE, [46023, 46025]),
    "1 ene 2 ene 4 ene": (_DATE, [46023, 46024, 46026]), "15 ene 15 feb 15 abr": (_DATE, [46037, 46068, 46127]), "15 ene 15 feb 15 mar": (_DATE, [46037, 46068, 46096]), "28 feb 31 mar": (_DATE, [46081, 46112]), "28 feb 28 mar": (_DATE, [46081, 46109]), "30 abr 31 may": (_DATE, [46142, 46173]),
    "igual": (_DATE, [46052, 46052]), "8:00": (_HOUR, [1 / 3]), "8:00 8:30": (_HOUR, [1 / 3, 1 / 3 + 1 / 48]), "23:00": (_HOUR, [23 / 24]), "30 ene 8:00": (_MOMENT, [46052 + 1 / 3]), "30 ene 8:00 9:00": (_MOMENT, [46052 + 1 / 3, 46052.375]), "15 ene 8:00 15 feb 8:00": (_MOMENT, [46037 + 1 / 3, 46068 + 1 / 3]),
    "mes": ("mmm-yy", [46023]), "mes dos": ("mmm-yy", [46023, 46054]), "día": ("dddd", [46052]), "minutos": ("mm:ss", [1 / 1440]), "horas de más": ("[h]:mm", [1.5]), "5 %": ("0%", [0.05]), "5 % 10 %": ("0%", [0.05, 0.1]), "$ 5": ('"$"#,##0.00', [5]), "texto 5": ("@", ["'5"]), "fecha y 5": (_DATE, [46052, "x", 5]),
    "millar": ("#,##0", [1000]), "mes 30": ("mmm-yy", [46052]), "mes entero 1": ("mmmm yyyy", [46023]), "año 1": ("yyyy", [46023]), "mes suelto 1": ("mmm", [46023]), "30 abr 30 jun": (_DATE, [46142, 46203]), "mes 15": ("mmm-yy", [46037]),
    **{f"formato {code}": (code, [46052]) for code in ("yyyy", "mmmm", "d-mmm", "dd", "mmmm yyyy", "hh:mm", "yyyy-mm-dd hh:mm", "dddd dd", "m/d", "yy", "h", "ss", "[h]", "dd hh", "mm")},
    "fecha 2": (_DATE, [2]), "fecha 2 fecha 1": (_DATE, [2, 1]), "año dos": ("yyyy", [46023, 46388]), "tres horas": (_HOUR, [0.25, 0.5, 0.75]), "tres horas dispares": (_HOUR, [0.25, 0.5, 0.6]), "1:00 0:30": (_HOUR, [1 / 24, 1 / 48]), "31 ene 2 mar 31 mar": (_DATE, [46053, 46083, 46112]),
    "31 mar 30 abr": (_DATE, [46112, 46142]), "30 ene 30 mar": (_DATE, [46052, 46111]), "30 dic 30 ene": (_DATE, [46021, 46052]), "29 ene 28 feb": (_DATE, [46051, 46081]), "15 ene 8:00 15 feb 9:00": (_MOMENT, [46037 + 1 / 3, 46068.375]), "fecha _": (_DATE, [46052, None]), "fecha x fecha": (_DATE, [46052, "x", 46060]), "tres semanas": (_DATE, [46027, 46034, 46041]),
}  # fmt: skip
_WAYS = ("abajo", "arriba")
_FEW = (
    "1",
    "1 2",
    "a",
    "Item 1",
    "lunes",
    "enero marzo",
    "=A10*2",
    "1 a 2 b",
    "Item 1 Item 3",
    "VERDADERO",
    "Q4",
    "2 4 8",
    "1 2 a",
)
_FEW_DATED = (
    "30 ene",
    "15 ene 15 feb",
    "31 ene 28 feb",
    "8:00",
    "30 ene 8:00",
    "5 ene 12 ene",
    "mes",
)
# (semilla, hacia dónde, tipo). Los tipos son los del menú que sale tras arrastrar.
FILLS: list[tuple[str, str, str]] = [
    *((name, way, "normal") for name in (*_PLAIN, *_DATED) for way in _WAYS),
    *((name, "derecha", "normal") for name in (*_FEW, *_FEW_DATED)),
    *((name, "izquierda", "normal") for name in ("1 2", "Item 3 Item 1", "=A10*2")),
    *((name, "abajo", kind) for name in (*_FEW, *_FEW_DATED) for kind in ("copia", "serie", "sinformato", "formatos")),
    *((name, "arriba", "serie") for name in ("1", "a", "Item 1", "lunes")),
    *((name, "abajo", kind) for name in _FEW_DATED for kind in ("días", "laborables", "meses", "años")),
    *((name, "abajo", kind) for name in ("1 2", "2 4 8", "1 3") for kind in ("lineal", "geométrica")),
]  # fmt: skip


def seed_of(name: str) -> tuple[str, list[object]]:
    """El formato de número y lo que hay escrito antes de rellenar."""
    return _DATED[name] if name in _DATED else ("General", _PLAIN[name])


def copying_summary(package: Package) -> dict[str, str]:
    """El libro como sheets_summary, con el aspecto entero de cada celda en vez de su negrita."""
    info = read_workbook_info(package)
    strings, rich = read_shared_strings(package)
    found = {}
    own = {}
    for item in info.sheets:
        sheet = read_sheet(package.parts[item.part].data, strings, rich)
        for row, cells in sorted(sheet.rows.items()):
            for column in sorted(cells):
                key = f"{item.name} {column_letters(column)}{row}"
                own[key] = cell_summary(sheet, row, column, info.styles)
    spots = {f"{item.name} " for item in info.sheets}
    for key, text in sheets_summary(package).items():
        place = next((key.removeprefix(name) for name in spots if key.startswith(name)), "")
        if not (place[:1].isupper() and place[-1:].isdigit()):
            found[key] = text
    return found | own


def cell_summary(sheet: Sheet, row: int, column: int, styles: Sequence[CellStyle]) -> str:
    """Lo que tiene una celda guardada, sus tramos y en qué se aparta del estilo normal."""
    cell, plain = sheet.rows[row][column], flat_look(asdict(styles[0]))
    formula = own_formula(sheet, row, column)
    look = flat_look(asdict(styles[cell.style]))
    items = _short({k: v for k, v in look.items() if v != plain.get(k)})
    area = f" {{{formula.area}}}" if formula and formula.area else ""
    text = f"={formula.text}{area}" if formula else shown(cell.value)
    runs = f" ({len(cell.runs)} tramos)" if cell.runs else ""
    return f"{text}{runs} [{' '.join(items)}]"


def _short(look: dict[str, object]) -> list[str]:
    """Los atributos de un estilo; cuatro bordes iguales van como uno."""
    look.pop("number_format_is_builtin", None)
    sides = {key: value for key, value in look.items() if key.startswith("border.")}
    lines = {key.partition(".")[2].partition(".")[2]: value for key, value in sides.items()}
    if len(sides) == 4 * len(lines) and all(look[k] == lines[k.split(".", 2)[2]] for k in sides):
        look = {k: v for k, v in look.items() if k not in sides}
        look |= {f"border.{key}": value for key, value in lines.items()}
    return [f"{key}={value}" for key, value in look.items()]


def shown(value: object) -> str:
    """Un valor sin confundir el texto "5" con el número 5."""
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.12g}"
    return repr(value) if isinstance(value, str) else str(value)
