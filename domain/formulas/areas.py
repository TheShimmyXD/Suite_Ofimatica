"""Qué celdas nombra una fórmula."""

from __future__ import annotations

import re
from collections.abc import Iterator

from domain.formulas.moving import SHEET_NAME
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_number

_CELL = r"\$?[A-Za-z]{1,3}\$?[0-9]{1,7}"
# En orden: lo que no son celdas (textos y corchetes) va antes, y con ellos
# las de otro libro. Una hoja puede ir entre comillas.
_RX_AREA = re.compile(
    rf"""
      (?P<keep> "(?:[^"]|"")*" | \[(?:[^\[\]]|\[[^\[\]]*\])*\](?:[\w.]*!{_CELL}(?::{_CELL})?)? )
    | (?: (?: '(?P<quoted>(?:[^']|'')*)' | (?P<sheet>{SHEET_NAME}) ) ! )?
      (?P<area> {_CELL}(?::{_CELL})?
              | \$?[A-Za-z]{{1,3}}:\$?[A-Za-z]{{1,3}}
              | \$?[0-9]{{1,7}}:\$?[0-9]{{1,7}} )
      (?![\w.(!\\?])
    | [\w.\\?]+
    """,
    re.VERBOSE,
)


def areas_in(text: str) -> Iterator[tuple[str | None, Area]]:
    """Cada celda o rango, con el nombre de su hoja; None es la hoja de la fórmula."""
    for match in _RX_AREA.finditer(text):
        found = match["area"]
        if found is None:
            continue
        area = _area(found.replace("$", ""))
        if area is not None:
            sheet = match["quoted"].replace("''", "'") if match["quoted"] else match["sheet"]
            yield sheet, area


def _area(text: str) -> Area | None:
    first, _, last = text.partition(":")
    try:
        if first.isdigit():
            top, bottom = sorted((int(first), int(last)))
            return Area(top, 1, bottom, MAX_COLUMN)
        if first.isalpha():
            left, right = sorted((column_number(first), column_number(last)))
            return Area(1, left, MAX_ROW, right)
        return Area.parse(text)
    except ValueError:
        # Una palabra con forma de celda, como un nombre que no cabe en la hoja.
        return None
