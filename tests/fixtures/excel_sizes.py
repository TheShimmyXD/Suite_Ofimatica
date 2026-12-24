"""
Qué deja el Excel 2024 del autor al cambiar anchos, altos y formato de filas y columnas enteras.

CASES son los cambios, sobre sizes.xlsx. El banco (excel_sizes.json) guarda en "base" las partes de
ese libro como las escribe Excel sin cambiar nada, y por caso lo que quedó distinto. Lo escribe
Agente_Suite_Ofimatica/juez/medidas.py.
"""

from __future__ import annotations

from dataclasses import asdict
from xml.etree import ElementTree

from domain.sheets.references import column_letters
from paths import ROOT
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.styles_reader import read_styles
from tests.fixtures.excel_formats import flat_look

BANK = ROOT / "tests" / "fixtures" / "excel_sizes.json"
# Lo que se mira: el bloque con datos y, lejos de él, una fila y una columna sin nada.
ROWS = (*range(1, 15), 1000)
COLUMNS = (*range(1, 13), 30)

_ALL = ["left", "right", "top", "bottom", "inside_h", "inside_v"]
_SHEET_ROWS, _SHEET = "1:1048576", "A:XFD"


def _line(area: str, edges: list[str], style: str | None = "thin", color: str | None = None):
    return [area, {"edges": edges, "line": style, "line_color": color}]


def _each(key: str, places: str, value: object) -> dict[str, list[list]]:
    return {f"{key} {place} {value}": [[place, {key: value}]] for place in places.split()}


CASES: dict[str, list[list]] = {
    **_each("width", "B:C B:B A:A D:D E:E F:F B:E C2 H:I", 20),
    **_each("width", "B:B A:A", 8.43),
    **_each("width", "B:B H:H", 0),
    **_each("width", "B:B", 255),
    **_each("width", _SHEET, 12),
    **_each("height", "2:2 3:4 5:5 6:6 4:9 7:7 11:12 B2", 25),
    **_each("height", "2:2 3:3", 15),
    **_each("height", "2:2", 12.3),
    **_each("height", "2:2 11:11", 0),
    **_each("height", "2:2", 409),
    **_each("height", _SHEET_ROWS, 20),
    **_each("autofit", f"A:A B:B C:C D:D E:E F:F H:H I:I B:E {_SHEET}", "columns"),
    **_each("autofit", f"2:2 3:3 4:4 5:5 6:6 9:9 11:11 2:9 {_SHEET_ROWS}", "rows"),
    "autofit fila con alto y letra": [["8:8", {"height": 50}], ["8:8", {"autofit": "rows"}]],
    **_each("hidden", f"B:B B:C A:A E:E F:F F:G H:I {_SHEET}", True),
    **_each("hidden", f"C:E D:D {_SHEET}", False),
    **_each("hidden", "2:3 4:4 7:7 11:12", True),
    **_each("hidden", f"5:5 4:9 9:9 {_SHEET_ROWS}", False),
    "ocultar y mostrar": [["B:B", {"hidden": True}], ["A:C", {"hidden": False}]],
    "ocultar y dar ancho": [["B:B", {"hidden": True}], ["B:B", {"width": 9}]],
    "ancho cero y mostrar": [["B:B", {"width": 0}], ["A:C", {"hidden": False}]],
    "alto cero y mostrar": [["2:2", {"height": 0}], ["1:3", {"hidden": False}]],
    **_each("bold", f"B:B E:E D:D A:A H:H I:I B:E 3:3 4:4 2:2 5:5 11:11 2:4 {_SHEET}", True),
    **_each("bold", "E:E 4:4", False),
    **_each("fill", f"A:A E:E 4:4 11:11 {_SHEET} {_SHEET_ROWS}", "92D050"),
    **_each("fill", f"4:4 {_SHEET}", "none"),
    **_each("size", f"A:A B:B H:H 2:2 3:3 11:11 {_SHEET}", 20),
    **_each("size", "2:2 H:H", 8),
    **_each("wrap", "B:B H:H 2:2 11:11", True),
    **_each("number_format", "C:C 2:2", "#,##0.00"),
    **_each("horizontal", "B:B E:E 4:4", "center"),
    "columna y despues fila": [["A:A", {"fill": "92D050"}], ["11:11", {"bold": True}]],
    "fila y despues columna": [["11:11", {"bold": True}], ["A:A", {"fill": "92D050"}]],
    "fila y columna con lo mismo": [["11:11", {"fill": "FF0000"}], ["A:A", {"fill": "92D050"}]],
    "poner y quitar en columna": [["B:B", {"bold": True}], ["B:B", {"bold": False}]],
    "poner y quitar en fila": [["11:11", {"bold": True}], ["11:11", {"bold": False}]],
    "bordes en columnas": [_line("B:C", _ALL)],
    "bordes fuera en columnas": [_line("G:H", _ALL[:4], "thick", "FF0000")],
    "borde derecho en columna": [_line("G:G", ["right"])],
    "sin bordes en la columna vecina": [_line("G:G", _ALL), _line("H:H", _ALL, None)],
    "bordes en columna de una fila con borde": [_line("C:C", ["left"])],
    "bordes en filas": [_line("11:12", _ALL)],
    "borde abajo en fila": [_line("11:11", ["bottom"])],
    "borde grueso abajo en fila": [_line("11:11", ["bottom"], "thick")],
    "sin bordes en la fila vecina": [_line("11:11", _ALL), _line("12:12", _ALL, None)],
    "sin bordes en fila con borde": [_line("4:4", _ALL, None)],
    "bordes en toda la hoja": [_line(_SHEET, _ALL)],
}


def picture(sheet_xml: str, styles_xml: str, strings: str) -> dict:
    """Lo que se compara: medidas de cada fila y columna, y cómo se ve cada posición."""
    items = ElementTree.fromstring(strings) if strings else ()
    sheet = read_sheet(sheet_xml.encode(), ["".join(item.itertext()) for item in items])
    styles = read_styles(ElementTree.fromstring(styles_xml))
    found: dict[str, object] = {}
    root = ElementTree.fromstring(sheet_xml)
    space = root.tag.removesuffix("worksheet")
    defaults = dict(root.find(f"{space}sheetFormatPr").attrib)
    found["defaults"] = {key: value for key, value in defaults.items() if "}" not in key}
    lines = {("column", column): {} for column in COLUMNS} | {("row", row): {} for row in ROWS}
    for item in root.iter(f"{space}col"):
        for column in COLUMNS:
            if int(item.get("min")) <= column <= int(item.get("max")):
                lines["column", column] = dict(item.attrib)
    for item in root.iter(f"{space}row"):
        if int(item.get("r")) in ROWS:
            lines["row", int(item.get("r"))] = dict(item.attrib)
    skipped = {"min", "max", "r", "spans", "s", "style", "customFormat"}
    for (kind, number), item in lines.items():
        name = column_letters(number) if kind == "column" else str(number)
        found[name] = {k: v for k, v in item.items() if k not in skipped and "}" not in k}
    for row in ROWS:
        for column in COLUMNS:
            look = asdict(styles[sheet.style_at(row, column)])
            found[f"{column_letters(column)}{row}"] = flat_look(look)
    return found


def difference(before: dict, after: dict) -> dict:
    """Por fila, columna o celda, los atributos que cambiaron; None es que ya no está."""
    found = {}
    for name, new in after.items():
        old = before[name]
        changed = {k: new.get(k) for k in sorted({*old, *new}) if old.get(k) != new.get(k)}
        if changed:
            found[name] = changed
    return found


__all__ = ["BANK", "CASES", "COLUMNS", "ROWS", "difference", "picture"]
