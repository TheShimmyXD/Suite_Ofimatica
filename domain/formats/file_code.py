"""
El formato de número como está en el archivo, pasado a como lo escribe el Excel del autor.

El archivo lo guarda siempre en inglés: #,##0.00 y [Red]. parse_format lee #.##0,00 y [Rojo].
"""

from __future__ import annotations

import re
from functools import lru_cache

from domain.formats.names import REGIONS

# Los formatos que el archivo nombra solo por número y que Excel muestra según la región: español
# de Colombia, medidos en tests/fixtures/excel_display.json. En la norma (18.8.30) son otros.
_PESOS = '"$"\\ '
LOCAL_FORMATS = {
    5: f"{_PESOS}#,##0",
    6: f"{_PESOS}#,##0",
    7: f"{_PESOS}#,##0.00",
    8: f"{_PESOS}#,##0.00",
    14: "d/mm/yyyy",
    22: "d/mm/yyyy h:mm",
    37: "#,##0",
    38: "#,##0;[Red]\\-#,##0",
    39: "#,##0.00",
    40: "#,##0.00;[Red]\\-#,##0.00",
    41: '_-* #,##0_-;\\-* #,##0_-;_-* "-"_-;_-@_-',
    42: f'_-{_PESOS}* #,##0_-;\\-{_PESOS}* #,##0_-;_-{_PESOS}* "-"_-;_-@_-',
    43: '_-* #,##0.00_-;\\-* #,##0.00_-;_-* "-"??_-;_-@_-',
    44: f'_-{_PESOS}* #,##0.00_-;\\-{_PESOS}* #,##0.00_-;_-{_PESOS}* "-"??_-;_-@_-',
    47: "mm:ss.0",
}
_COLORS = {
    "BLACK": "NEGRO",
    "BLUE": "AZUL",
    "CYAN": "CIAN",
    "GREEN": "VERDE",
    "MAGENTA": "MAGENTA",
    "RED": "ROJO",
    "WHITE": "BLANCO",
    "YELLOW": "AMARILLO",
}
_SYSTEM_REGIONS = {"F800", "F400"}

# Un texto entre comillas, un corchete, un carácter escapado o cualquier otro.
_RX_PIECE = re.compile(r'"[^"]*"?|\[[^\]]*\]?|[\\_*].?|.', re.DOTALL)
_RX_ELAPSED = re.compile(r"\[(h+|m+|s+)\]", re.IGNORECASE)
_RX_REGION = re.compile(r"\[\$([^-\]]*)-([0-9A-F]+)\]", re.IGNORECASE)
_DATE_LETTERS = set("dmyhsDMYHS")
_SWAPPED = {",": ".", ".": ","}


@lru_cache(maxsize=1024)
def to_local(code: str) -> str:
    """El mismo formato, escrito para parse_format."""
    return ";".join("".join(_section(pieces)) for pieces in split_sections(code))


def split_sections(code: str) -> list[list[str]]:
    """Las secciones del formato, cada una en sus piezas: un carácter, un texto o un corchete."""
    sections: list[list[str]] = [[]]
    for piece in _RX_PIECE.findall(code):
        if piece == ";":
            sections.append([])
        else:
            sections[-1].append(piece)
    return sections


def is_date_section(pieces: list[str]) -> bool:
    return any(piece in _DATE_LETTERS or _RX_ELAPSED.fullmatch(piece) for piece in pieces)


def _section(pieces: list[str]) -> list[str]:
    is_date = is_date_section(pieces)
    result = []
    for index, piece in enumerate(pieces):
        if piece[0] == "[":
            piece = _bracket(piece)
        elif piece in _SWAPPED:
            # En una fecha solo el punto delante de un cero es la coma decimal de los segundos.
            decimal = piece == "." and pieces[index + 1 : index + 2] == ["0"]
            piece = f"\\{piece}" if is_date and not decimal else _SWAPPED[piece]
        result.append(piece)
    return result


def _bracket(piece: str) -> str:
    name = piece[1:-1].upper()
    if name in _COLORS:
        return f"[{_COLORS[name]}]"
    if region := _RX_REGION.fullmatch(piece):
        known = region[2].upper() in REGIONS.keys() | _SYSTEM_REGIONS
        # Una región sin medir se escribe con los nombres propios.
        return piece if known or region[1] else ""
    return piece.replace(".", ",") if name[:1] in ("<", ">", "=") else piece
