"""
Las muestras de comparar versiones que escribe la suite: looks.xlsx, con una forma de escribir un
formato por celda. Lo que Excel deja de cada una, en looks_saved.xlsx, lo trae juez/versiones.py.

Uso: .venv/bin/python -m tests.fixtures.looks_book
"""

from __future__ import annotations

from paths import VERSIONS_DIR
from tests.fixtures.styled_book import ACCOUNTING, StyleTable
from tests.fixtures.xlsx_package import Book, build_parts, write_book

_FONT = '<sz val="11"/><color theme="1"/><name val="Calibri"/>'
_BLACK = '<sz val="11"/><name val="Calibri"/>'


def _pattern(kind: str, front: str = "", back: str = "") -> str:
    colors = (f"<fgColor {front}/>" if front else "") + (f"<bgColor {back}/>" if back else "")
    return f'<patternFill patternType="{kind}">{colors}</patternFill>'


def _left(style: str, color: str = "") -> str:
    inner = f"<color {color}/>" if color else ""
    return f'<left style="{style}">{inner}</left><right/><top/><bottom/><diagonal/>'


# Lo que cada celda de la columna A cambia del formato corriente.
LOOKS: dict[str, dict[str, str]] = {
    "fill none with colors": {"fill": _pattern("none", 'rgb="FFFF0000"', 'rgb="FF00FF00"')},
    "solid without back": {"fill": _pattern("solid", 'rgb="FFFFFF00"')},
    "solid with back": {"fill": _pattern("solid", 'rgb="FFFFFF00"', 'rgb="FF0000FF"')},
    "solid without alpha": {"fill": _pattern("solid", 'rgb="00FFFF00"')},
    "solid in lowercase": {"fill": _pattern("solid", 'rgb="ffaabbcc"')},
    "solid with a short tint": {"fill": _pattern("solid", 'theme="4" tint="0.6"')},
    "solid with a dark tint": {"fill": _pattern("solid", 'theme="5" tint="-0.25"')},
    "solid automatic": {"fill": _pattern("solid", 'auto="1"')},
    "stripes without colors": {"fill": _pattern("lightUp")},
    "stripes with one color": {"fill": _pattern("lightUp", 'rgb="FFFF0000"')},
    "stripes with system colors": {"fill": _pattern("lightUp", 'indexed="64"', 'indexed="65"')},
    "line without color": {"border": _left("thin")},
    "line automatic": {"border": _left("thin", 'auto="1"')},
    "line with the system color": {"border": _left("thin", 'indexed="64"')},
    "line none": {"border": _left("none", 'rgb="FFFF0000"')},
    "bottom": {"align": 'vertical="bottom"'},
    "general": {"align": 'horizontal="general"'},
    "no turn": {"align": 'textRotation="0" indent="0" wrapText="0"'},
    "indent without a side": {"align": 'indent="2"'},
    "font without color": {"font": _BLACK},
    "font automatic": {"font": '<sz val="11"/><color auto="1"/><name val="Calibri"/>'},
    "font with the system color": {
        "font": '<sz val="11"/><color indexed="64"/><name val="Calibri"/>'
    },
    "underline none": {"font": f'<u val="none"/>{_FONT}'},
    "underline single": {"font": f'<u val="single"/>{_FONT}'},
    "bold turned off": {"font": f'<b val="0"/>{_FONT}'},
    "size with decimals": {"font": '<sz val="10.30"/><color theme="1"/><name val="Calibri"/>'},
    "date with bars": {"code": "dd/mm/yyyy"},
    "date with escaped bars": {"code": "dd\\/mm\\/yyyy"},
    "short date of the region": {"code": "d/mm/yyyy"},
    "date with dashes": {"code": "d-mmm-yy"},
    "date with a region": {"code": "[$-409]d-mmm-yy"},
    "red without a slash": {"code": "#,##0;[Red]-#,##0"},
    "color in capitals": {"code": "#,##0;[RED]-#,##0"},
    "quoted letters": {"code": '0" kg"'},
    "escaped letters": {"code": "0\\ \\k\\g"},
    "lowercase general": {"code": "general"},
    "own copy of a known one": {"code": "0.00"},
    "accounting": {"code": ACCOUNTING},
}


def looks() -> Book:
    table = StyleTable()
    rows = "".join(
        f'<row r="{row}"><c r="A{row}" s="{table.add(**parts)}"><v>-1234.5</v></c>'
        f'<c r="B{row}" t="inlineStr"><is><t>{name}</t></is></c></row>'
        for row, (name, parts) in enumerate(LOOKS.items(), 1)
    )
    return Book([f"<sheetData>{rows}</sheetData>"], parts={"xl/styles.xml": table.xml()})


if __name__ == "__main__":
    VERSIONS_DIR.mkdir(exist_ok=True)
    write_book(VERSIONS_DIR / "looks.xlsx", build_parts(looks()))
