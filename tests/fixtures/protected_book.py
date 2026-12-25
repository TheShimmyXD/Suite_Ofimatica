"""El libro protected.xlsx: hojas protegidas, con y sin clave, y una por cada permiso.

Todas las hojas traen las mismas celdas; solo cambia su <sheetProtection>. Las claves son de
prueba y van aquí a la vista: el juez las necesita para saber cuál acepta Excel.
"""

from __future__ import annotations

import base64
import hashlib

from tests.fixtures.structured_book import cell, rows_xml
from tests.fixtures.xlsx_package import STYLES as PLAIN_STYLES
from tests.fixtures.xlsx_package import Book

PASSWORD = "Clave ñ1"
OLD_PASSWORD = "vieja"
SPINS = 100_000
# Posición de cada formato en cellXfs: los tres primeros son los de todo libro de prueba.
FREE, HIDDEN, FREE_HIDDEN, FREE_BOLD = 3, 4, 5, 6
# En el archivo, "0" es que se permite. Los dos de elegir celdas nacen permitidos.
PERMISSIONS = (
    "formatCells", "formatColumns", "formatRows", "insertColumns", "insertRows",
    "insertHyperlinks", "deleteColumns", "deleteRows", "sort", "autoFilter", "pivotTables",
)  # fmt: skip
_ON = 'sheet="1" objects="1" scenarios="1"'


def modern_hash(password: str, salt: bytes, spins: int) -> str:
    """La cuenta de ECMA-376, 18.3.1.85: cada vuelta suma su número al final."""
    found = hashlib.sha512(salt + password.encode("utf-16-le")).digest()
    for turn in range(spins):
        found = hashlib.sha512(found + turn.to_bytes(4, "little")).digest()
    return base64.b64encode(found).decode()


def old_hash(password: str) -> str:
    """El número de 16 bits de Excel 2010 y anteriores (ECMA-376 parte 4, 14.7.1)."""
    found = 0
    for letter in reversed(password.encode("cp1252")):
        found = ((found >> 14) & 1) | ((found << 1) & 0x7FFF)
        found ^= letter
    found = ((found >> 14) & 1) | ((found << 1) & 0x7FFF)
    return f"{found ^ len(password) ^ 0xCE4B:04X}"


def modern_key(password: str) -> str:
    salt = b"suite-ofimatica1"
    return (
        f'algorithmName="SHA-512" hashValue="{modern_hash(password, salt, SPINS)}"'
        f' saltValue="{base64.b64encode(salt).decode()}" spinCount="{SPINS}"'
    )


# Nombre de la hoja -> atributos de su <sheetProtection>.
SHEETS: dict[str, str] = {
    "Cerrada": _ON,
    "Clave": f"{modern_key(PASSWORD)} {_ON}",
    "ClaveVieja": f'password="{old_hash(OLD_PASSWORD)}" {_ON}',
    "SinElegir": f'{_ON} selectLockedCells="1"',
    "NadaElegir": f'{_ON} selectLockedCells="1" selectUnlockedCells="1"',
    "SinObjetos": 'sheet="1"',
    # Lo que queda al desproteger: hay etiqueta, pero no protege.
    "Restos": 'formatCells="0" selectLockedCells="1"',
    "Todo": " ".join([_ON, *(f'{name}="0"' for name in PERMISSIONS)]),
    **{name: f'{_ON} {name}="0"' for name in PERMISSIONS},
    "Rangos": _ON,
}
_RANGES = (
    '<protectedRanges><protectedRange sqref="B2" name="Abierto"/>'
    f'<protectedRange {modern_key(PASSWORD)} sqref="B3" name="ConClave"/></protectedRanges>'
)


def styles() -> str:
    looks = "".join(
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyProtection="1">'
        f"<protection {marks}/></xf>"
        for marks in ('locked="0"', 'hidden="1"', 'locked="0" hidden="1"')
    )
    looks += looks[: looks.index("</xf>") + 5].replace('fontId="0"', 'fontId="1" applyFont="1"')
    return PLAIN_STYLES.replace('<cellXfs count="3">', '<cellXfs count="7">').replace(
        "</cellXfs>", f"{looks}</cellXfs>"
    )


def sheet(name: str) -> str:
    """B bloqueada y C libre; E2:F2 combinada libre, E3:F3 mitad y mitad; H2:I6, una lista."""
    rows = {
        1: [cell("A1", "Rótulo", style=1), cell("B1", "Bloqueada"), cell("C1", "Libre")],
        2: [cell("A2", "dos"), cell("B2", 2), cell("C2", 20, style=FREE)],
        3: [cell("A3", "tres"), cell("B3", formula="B2+1"), cell("C3", formula="C2+1", style=FREE)],
        4: [
            cell("B4", formula="B2*2", style=HIDDEN),
            cell("C4", formula="C2*2", style=FREE_HIDDEN),
        ],
        5: [cell("B5"), cell("C5", style=FREE)],
        6: [cell("B6", "fin"), cell("C6", "fin", style=FREE)],
        7: [cell("C7", "negrita", style=FREE_BOLD)],
        # Toda la fila 9 libre, para borrarla.
        9: [cell(f"{column}9", 9, style=FREE) for column in "ABC"],
    }
    rows[2] += [cell("E2", "junta", style=FREE), cell("F2", style=FREE)]
    rows[3] += [cell("E3", "mitad", style=FREE), cell("F3")]
    for row, (text, number) in enumerate([("Nombre", "Valor"), ("c", 3), ("a", 1), ("b", 2)], 2):
        rows.setdefault(row, []).extend(
            [cell(f"H{row}", text, style=FREE), cell(f"I{row}", number, style=FREE)]
        )
    formats = {9: f's="{FREE}" customFormat="1"'}
    columns = f'<cols><col min="11" max="11" width="9.140625" style="{FREE}"/></cols>'
    ranges = _RANGES if name == "Rangos" else ""
    return (
        columns
        + rows_xml(rows, formats)
        + f"<sheetProtection {SHEETS[name]}/>{ranges}"
        + '<autoFilter ref="H2:I5"/>'
        + '<mergeCells count="2"><mergeCell ref="E2:F2"/><mergeCell ref="E3:F3"/></mergeCells>'
        # Lo que A1 lleva encima, para saber si viaja al copiarla.
        + '<conditionalFormatting sqref="A1"><cfRule type="expression" dxfId="0" priority="1">'
        "<formula>TRUE</formula></cfRule></conditionalFormatting>"
        '<dataValidations count="2"><dataValidation type="whole" allowBlank="1" sqref="A1">'
        "<formula1>1</formula1><formula2>9</formula2></dataValidation>"
        '<dataValidation type="decimal" allowBlank="1" sqref="C3"><formula1>0</formula1>'
        "<formula2>1000</formula2></dataValidation></dataValidations>"
    )


def protected() -> Book:
    names = "".join(
        f'<definedName name="_xlnm._FilterDatabase" localSheetId="{number}" hidden="1">'
        f"{name}!$H$2:$I$5</definedName>"
        for number, name in enumerate(SHEETS)
    )
    return Book(
        [sheet(name) for name in SHEETS],
        {"xl/styles.xml": styles()},
        sheet_names=list(SHEETS),
        book_extra=f"<definedNames>{names}</definedNames>",
    )
