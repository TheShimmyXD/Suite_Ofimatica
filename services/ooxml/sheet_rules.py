"""Lo común de las reglas que una hoja lleva después de sus celdas, también en su extensión."""

from __future__ import annotations

import re
from xml.etree import ElementTree
from xml.etree.ElementTree import Element

from domain.sheets.references import Area
from services.ooxml.package import PackageError

X14 = "{http://schemas.microsoft.com/office/spreadsheetml/2009/9/main}"
XM = "{http://schemas.microsoft.com/office/excel/2006/main}"
# Las celdas ocupan casi toda la hoja y para las reglas no hacen falta.
_RX_CELLS = re.compile(rb"<((?:\w+:)?sheetData)(?:\s[^>]*)?>.*</\1>", re.DOTALL)


def parse_without_cells(data: bytes, sheet_part: str) -> Element:
    try:
        return ElementTree.fromstring(_RX_CELLS.sub(b"", data, count=1))
    except ElementTree.ParseError as exc:
        raise PackageError(f"{sheet_part} no es un XML válido") from exc


def read_areas(text: str) -> tuple[Area, ...]:
    """Las zonas de una regla: 'A1:B2 D4'."""
    return tuple(Area.parse(one) for one in text.split())
