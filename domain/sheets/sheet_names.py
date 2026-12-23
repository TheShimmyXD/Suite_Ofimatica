"""El nombre de una hoja, y el nombre y el sitio de su copia. Medido en excel_sheets.json."""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence

from domain.sheets.editing import EditError

MAX_LENGTH = 31
_FORBIDDEN = ":\\/?*[]"
# Excel en español la guarda para el historial de cambios de un libro compartido.
_RESERVED = "historial"
_RX_NUMBERED = re.compile(r"(.*)\(([0-9]+)\)", re.DOTALL)


def check_sheet_name(name: str, others: Collection[str]) -> None:
    """EditError si Excel no lo admite. others son los nombres de las demás hojas."""
    if not name:
        raise EditError("La hoja necesita un nombre.")
    if _length(name) > MAX_LENGTH:
        raise EditError(f"El nombre de una hoja no puede pasar de {MAX_LENGTH} caracteres.")
    if any(character in _FORBIDDEN for character in name):
        raise EditError(f"El nombre de una hoja no puede llevar {' '.join(_FORBIDDEN)}")
    if any(ord(character) < ord(" ") for character in name):
        raise EditError("El nombre de una hoja no puede llevar saltos de línea ni tabuladores.")
    if name.startswith("'") or name.endswith("'"):
        raise EditError("El nombre de una hoja no puede empezar ni terminar con un apóstrofo.")
    if name.casefold() == _RESERVED:
        raise EditError("Excel reserva el nombre Historial.")
    if name.casefold() in {other.casefold() for other in others}:
        raise EditError(f"Ya hay una hoja que se llama {name}.")


def copy_name(name: str, taken: Collection[str]) -> str:
    """El de la copia: Hoja1 (2), y de Hoja1 (2), Hoja1 (3). El que no cabe se recorta."""
    used = {other.casefold() for other in taken}
    base, number, gap = name, 2, " "
    if numbered := _RX_NUMBERED.fullmatch(name):
        base, number, gap = numbered[1], int(numbered[2]) + 1, ""
    while True:
        ending = f"{gap}({number})"
        found = _shortened(base, MAX_LENGTH - len(ending)) + ending
        if found.casefold() not in used:
            return found
        number += 1


def place_after(hidden: Sequence[bool], index: int) -> int:
    """Dónde pone Excel la copia de esa hoja: justo antes de la siguiente que está a la vista."""
    place = index + 1
    while place < len(hidden) and hidden[place]:
        place += 1
    return place


def _length(text: str) -> int:
    """Como cuenta Excel: un emoji vale por dos."""
    return len(text.encode("utf-16-le")) // 2


def _shortened(text: str, limit: int) -> str:
    while _length(text) > limit:
        text = text[:-1]
    return text
