"""
La dirección que recibe INDIRECT, como la lee el Excel en español.

Medido en tests/fixtures/excel_functions.json: con su segundo argumento en FALSO pide F2C3 (fila y
columna) y rechaza R2C3, que es lo que entiende el motor.
"""

from __future__ import annotations

import re

# Una dirección que no existe: con ella INDIRECT da #REF!.
NO_ADDRESS = "#REF!"

_PART = r"(?:\d+|\[-?\d+\])?"
_RX_SPANISH = re.compile(rf"(?:F(?P<row>{_PART}))?(?:C(?P<column>{_PART}))?", re.IGNORECASE)
_RX_ENGLISH = re.compile(rf"R{_PART}(?:C{_PART})?", re.IGNORECASE)
# Nombres de hoja entre comillas y columnas de tabla: ahí cabe cualquier signo.
_RX_QUOTED = re.compile(r"'(?:[^']|'')*'|\[(?:[^\[\]]|\[[^\]]*\])*\]")
# Una lista de rangos o una fórmula no son una dirección.
_RX_NOT_ADDRESS = re.compile(r"[,;()]")


def address_to_engine(text: str, a1_style: bool = True) -> str:
    """La misma dirección como la entiende el motor."""
    if _RX_NOT_ADDRESS.search(_RX_QUOTED.sub("", text)):
        return NO_ADDRESS
    if a1_style:
        return text
    sheet, mark, area = text.rpartition("!")
    corners = [_corner(corner) for corner in area.split(":")]
    return NO_ADDRESS if None in corners else f"{sheet}{mark}{':'.join(corners)}"


def _corner(text: str) -> str | None:
    """F2C3 pasa a R2C3; un nombre definido queda igual."""
    if not text or _RX_ENGLISH.fullmatch(text):
        return None
    match = _RX_SPANISH.fullmatch(text)
    if match is None:
        return text
    row, column = match["row"], match["column"]
    return ("" if row is None else f"R{row}") + ("" if column is None else f"C{column}")
