"""
Qué deja el Excel 2024 del autor en el archivo al cambiar el formato de unas celdas.

CASES son los cambios, sobre formats.xlsx. El banco (excel_formats.json) guarda, por caso, lo que
quedó distinto: por celda, los atributos de su estilo y su contenido; por fila, su alto; y las
combinadas. Lo escribe Agente_Suite_Ofimatica/juez/formato.py.
"""

from __future__ import annotations

from dataclasses import asdict
from enum import Enum
from xml.etree import ElementTree

from domain.sheets.cells import Cell, Sheet
from domain.sheets.references import Area, column_letters
from domain.sheets.styles import CellStyle
from paths import ROOT
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.styles_reader import read_styles

BANK = ROOT / "tests" / "fixtures" / "excel_formats.json"
SEEN = Area.parse("A1:J14")

_ALL = ["left", "right", "top", "bottom", "inside_h", "inside_v"]
_OUTSIDE, _INSIDE = _ALL[:4], _ALL[4:]
_MERGE = {"merge": "merge"}


def _line(area: str, edges: list[str], style: str | None = "thin", color: str | None = None):
    return [area, {"edges": edges, "line": style, "line_color": color}]


# Por caso, los cambios en orden: [área, qué se cambia].
CASES: dict[str, list[list]] = {
    "negrita": [["B2:C3", {"bold": True}]],
    "sin negrita": [["B4", {"bold": False}]],
    "cursiva": [["B2", {"italic": True}]],
    "subrayado": [["B2:B4", {"underline": True}]],
    "sin subrayado": [["B4", {"underline": False}]],
    "tachado": [["B2", {"strike": True}]],
    "letra": [["B2:B4", {"font": "Arial"}]],
    "letra 20": [["B2", {"size": 20}]],
    "letra 20 y vuelve a 11": [["B2", {"size": 20}], ["B2", {"size": 11}]],
    "letra 8": [["B2:D2", {"size": 8}]],
    "letra 20 en vacia": [["B12", {"size": 20}]],
    "letra 20 en alto fijo": [["C6", {"size": 20}]],
    "letra 20 en combinada": [["F2:G3", {"size": 20}]],
    "letra 20 en formula": [["B5", {"size": 20}]],
    "letra 20 en ajustada": [["C5", {"size": 20}]],
    "Arial 11 en fila sola": [["B8", {"font": "Arial"}]],
    "color de letra": [["B2:C2", {"color": "FF0000"}]],
    "color automatico": [["B4", {"color": "auto"}]],
    "relleno": [["B2:B4", {"fill": "92D050"}]],
    "sin relleno": [["B2:B4", {"fill": "none"}]],
    "relleno en vacias": [["H12:I13", {"fill": "92D050"}]],
    "centro": [["B2:C2", {"horizontal": "center"}]],
    "derecha con sangria": [["B10", {"horizontal": "right"}]],
    "centro con sangria": [["B10", {"horizontal": "center"}]],
    "general": [["B4", {"horizontal": "general"}]],
    "general con sangria": [["B10", {"horizontal": "general"}]],
    "sangria": [["B2:C2", {"indent": 1}]],
    "sangria al centro": [["B4", {"indent": 1}]],
    "menos sangria": [["B10", {"indent": -1}]],
    "sin sangria": [["B10", {"indent": -2}]],
    "sangria a la derecha": [["B2", {"horizontal": "right"}], ["B2", {"indent": 1}]],
    "arriba": [["B2", {"vertical": "top"}]],
    "abajo": [["B4", {"vertical": "bottom"}]],
    "ajustar": [["B3", {"wrap": True}]],
    "ajustar vacia": [["B12", {"wrap": True}]],
    "ajustar combinada": [["F2:G3", {"wrap": True}]],
    "sin ajustar": [["C5", {"wrap": False}]],
    "ajustar y quitar": [["B3", {"wrap": True}], ["B3", {"wrap": False}]],
    "miles": [["C2:C3", {"number_format": "#,##0.00"}]],
    "porcentaje": [["C2", {"number_format": "0%"}]],
    "fecha": [["C2", {"number_format": "m/d/yyyy"}]],
    "propio": [["C2:C3", {"number_format": '0.0" m3"'}]],
    "propio que ya esta": [["C2", {"number_format": "0.000"}]],
    "texto": [["C2", {"number_format": "@"}]],
    "vuelve a general": [["B4", {"number_format": "General"}]],
    "bordes todos": [_line("B2:D3", _ALL)],
    "bordes fuera": [_line("B2:D3", _OUTSIDE)],
    "bordes fuera gruesos": [_line("B2:D3", _OUTSIDE, "thick", "FF0000")],
    "borde abajo": [_line("B2:D3", ["bottom"])],
    "borde abajo doble": [_line("B8:C8", ["bottom"], "double")],
    "borde arriba doble": [_line("B8:C8", ["top"], "double")],
    "sin bordes": [_line("B4", _ALL, None)],
    "sin bordes, la vecina": [_line("B2:C3", _ALL), _line("D2:D3", _ALL, None)],
    "sin bordes, la de abajo": [_line("B8:C8", _ALL), _line("B9:C9", _ALL, None)],
    "borde sobre el de la vecina": [
        _line("B8:C8", _ALL, "medium"),
        _line("D8:E9", _ALL, "thin", "00B050"),
    ],
    "borde abajo y arriba de la otra": [
        _line("B8", ["bottom"], "medium"),
        _line("B9", ["top"], "thin"),
    ],
    "bordes en combinada": [_line("F2:G3", _ALL)],
    "bordes junto a B4": [_line("C4:D5", _ALL)],
    "combinar": [["B8:D8", {"merge": "merge"}]],
    "combinar y centrar": [["B8:D9", {"merge": "center"}]],
    "combinar con la primera vacia": [["B9:D9", {"merge": "merge"}]],
    "combinar vacias": [["H12:I13", {"merge": "merge"}]],
    "combinar con estilos": [["B4:D5", {"merge": "merge"}]],
    "combinar una letra con todo": [["A4:B4", {"merge": "center"}]],
    "separar": [["F2:G3", {"merge": "split"}]],
    "separar desde una": [["F2", {"merge": "split"}]],
    "combinar encima de otra": [["E2:F2", {"merge": "merge"}]],
    "combinar con bordes": [_line("B8:D9", _ALL), ["B8:D9", {"merge": "center"}]],
    "combinar y separar": [["B8:D9", {"merge": "center"}], ["B8:D9", {"merge": "split"}]],
    "combinar una celda": [["B8", _MERGE]],
    "combinar por filas": [["B8:D9", {"merge": "across"}]],
    "combinar por filas con otra": [["E2:G3", {"merge": "across"}]],
    "combinar toma la primera por filas": [
        ["J12", {"put": "=C2"}],
        ["I13", {"put": 5}],
        ["H12:J13", _MERGE],
    ],
    "combinar mueve una formula": [["C9", {"put": "=C2*2"}], ["B9:D9", _MERGE]],
    "combinar con formula vacia": [["B9", {"put": '=""'}], ["B9:D9", _MERGE]],
    "combinar toma el estilo del valor": [
        ["H12", {"fill": "92D050"}],
        ["I12", {"put": "x"}],
        ["H12:I13", _MERGE],
    ],
    "combinar vacias, estilo dentro": [["I12", {"fill": "92D050"}], ["H12:I13", _MERGE]],
    "combinar vacias, estilo en la esquina": [["H12", {"fill": "92D050"}], ["H12:I13", _MERGE]],
    "combinar con un lado": [_line("B9:D9", ["bottom"]), ["B8:D9", _MERGE]],
    "combinar con un lado a medias": [_line("B9:C9", ["bottom"]), ["B8:D9", _MERGE]],
    "combinar con un lado de dos colores": [
        _line("B9", ["bottom"], "thin", "FF0000"),
        _line("C9:D9", ["bottom"]),
        ["B8:D9", _MERGE],
    ],
    "combinar con bordes en la esquina": [_line("B8", ["left", "top"]), ["B8:D9", _MERGE]],
    "combinar con bordes dentro": [_line("B8:D9", _INSIDE), ["B8:D9", _MERGE]],
    "combinar con bordes dentro, sin la esquina": [_line("C8", ["right"]), ["B8:D9", _MERGE]],
    "combinar con bordes dentro y un lado": [
        _line("B8:D9", _INSIDE),
        _line("B9:D9", ["bottom"]),
        ["B8:D9", _MERGE],
    ],
    "combinar con bordes dentro y un lado a medias": [
        _line("B8:D9", _INSIDE),
        _line("B9", ["bottom"]),
        ["B8:D9", _MERGE],
    ],
    "combinar una fila con bordes dentro": [_line("B8:D8", ["inside_v"]), ["B8:D8", _MERGE]],
    "combinar una fila con todos los bordes": [_line("B9:D9", _ALL), ["B9:D9", _MERGE]],
    "combinar junto a un borde": [_line("E8:E9", ["left"]), ["B8:D9", _MERGE]],
    "combinar junto a un borde a medias": [_line("E8", ["left"]), ["B8:D9", _MERGE]],
    "combinar una fila con borde medio": [_line("B8", _OUTSIDE, "medium"), ["B8:C8", _MERGE]],
    "combinar dos filas con borde medio": [_line("B8", _OUTSIDE, "medium"), ["B8:C9", _MERGE]],
    "combinar con doble abajo": [_line("B9:D9", ["bottom"], "double"), ["B8:D9", _MERGE]],
    "combinar con doble a medias": [_line("B9:C9", ["bottom"], "double"), ["B8:D9", _MERGE]],
    "combinar B4 y C4": [["B4:C4", _MERGE]],
    "combinar B4 y B5": [["B4:B5", _MERGE]],
    "combinar B3 y B4": [["B3:B4", _MERGE]],
    "combinar mueve sin formato": [["A4", {"put": "q"}], ["A4:B4", _MERGE]],
    "combinar ajustada": [["C5:D5", _MERGE]],
    "combinar ajustada en dos filas": [["C5:C6", _MERGE]],
    "combinar ajustada y separar": [["C5:D5", _MERGE], ["C5:D5", {"merge": "split"}]],
    "combinar letra 20": [["B2", {"size": 20}], ["B2:C2", _MERGE]],
    "combinar letra 20 en dos filas": [["B2", {"size": 20}], ["B2:B3", _MERGE]],
    "combinar mueve letra 20": [["C9", {"size": 20}], ["B9:D9", _MERGE]],
    "separar desde fuera": [["B8:D9", _MERGE], ["A7:C8", {"merge": "split"}]],
    "separar ajustada": [["F2:G3", {"wrap": True}], ["F2", {"merge": "split"}]],
    "combinar con el boton": [["B8:D9", {"button": "MergeCenter"}]],
    "combinar con el boton y repetir": [
        ["B8", {"horizontal": "left"}],
        ["B8:D8", {"button": "MergeCenter"}],
        ["B8:D8", {"button": "MergeCenter"}],
    ],
    "combinar con el boton mas que la combinada": [
        ["E3", {"horizontal": "right"}],
        ["E2:G3", {"button": "MergeCenter"}],
    ],
    "combinar con el boton una celda": [["B8", {"button": "MergeCenter"}]],
}


def picture(sheet: Sheet, styles: tuple[CellStyle, ...]) -> dict:
    """Lo que se compara de una hoja: por celda, estilo y contenido; altos y combinadas."""
    cells = {}
    for row in range(SEEN.top, SEEN.bottom + 1):
        for column in range(SEEN.left, SEEN.right + 1):
            cell = sheet.cell(row, column) or Cell()
            look = _flat(asdict(styles[sheet.style_at(row, column)]))
            look["content"] = cell.formula.text if cell.formula else cell.value
            cells[f"{column_letters(column)}{row}"] = look
    rows = range(SEEN.top, SEEN.bottom + 1)
    heights = {str(row): sheet.row_formats[row].height for row in rows if row in sheet.row_formats}
    return {"cells": cells, "heights": heights, "merged": sorted(map(str, sheet.merged))}


def difference(before: dict, after: dict) -> dict:
    """Lo que cambió entre dos hojas, con el valor nuevo. Solo lo distinto."""
    cells = {
        spot: changed
        for spot, look in after["cells"].items()
        if (changed := {k: v for k, v in look.items() if v != before["cells"][spot][k]})
    }
    # 15 es el alto por defecto: tenerlo escrito o no se ve igual.
    old, new = before["heights"], after["heights"]
    heights = {
        row: new.get(row) or 15.0
        for row in sorted({*old, *new}, key=int)
        if (new.get(row) or 15.0) != (old.get(row) or 15.0)
    }
    found = {"cells": cells, "heights": heights}
    if before["merged"] != after["merged"]:
        found["merged"] = after["merged"]
    return found


def read_parts(sheet: str, styles: str, strings: str) -> dict:
    """La hoja que guardó Excel. Sus textos van en la tabla compartida."""
    items = ElementTree.fromstring(strings) if strings else ()
    texts = ["".join(item.itertext()) for item in items]
    look = read_styles(ElementTree.fromstring(styles))
    return picture(read_sheet(sheet.encode(), texts), look)


def _flat(look: dict, prefix: str = "") -> dict:
    """Un nivel por atributo ('font.bold') y los colores en un texto corto."""
    found = {}
    for key, value in look.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict) and "kind" in value and "tint" in value:
            kind = value["kind"].value if isinstance(value["kind"], Enum) else value["kind"]
            found[name] = f"{kind}:{value['value']}:{value['tint']:g}"
        elif isinstance(value, dict):
            found |= _flat(value, f"{name}.")
        else:
            found[name] = value
    return found


__all__ = ["BANK", "CASES", "difference", "picture", "read_parts"]
