"""Un CSV como libro: una hoja con sus valores y los formatos de número que piden."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime

from domain.delimited.records import Record
from domain.delimited.sheet_rows import cells_of
from domain.delimited.values import GENERAL
from domain.sheets.cells import Cell
from services.ooxml.blank_book import blank_book
from services.ooxml.package import Package
from services.ooxml.sheet_writer import patch_sheet
from services.ooxml.styles_writer import AddedFormat, add_cell_formats
from services.ooxml.workbook_reader import read_workbook_info, styles_part

# Los números menores son de los formatos que trae Excel (ECMA-376, parte 1, 18.8.30).
_FIRST_OWN_FORMAT = 164


def text_book(records: Sequence[Record], decimal: str, sheet_name: str, now: datetime) -> Package:
    """TooBigError si no cabe en una hoja."""
    package = blank_book(now, sheet_name)
    info = read_workbook_info(package)
    normal = info.styles[0]
    places, added, cells = {GENERAL: 0}, [], {}
    for row, column, found in cells_of(records, decimal):
        if found.code not in places:
            number = _FIRST_OWN_FORMAT + len(added)
            look = replace(
                normal,
                number_format_id=number,
                number_format=found.code,
                number_format_is_builtin=False,
            )
            added.append(AddedFormat(0, normal, look))
            places[found.code] = len(info.styles) + len(added) - 1
        cells[row, column] = Cell(found.value, style=places[found.code])
    _change(package, info.sheets[0].part, lambda data: patch_sheet(data, cells))
    _change(package, styles_part(package), lambda data: add_cell_formats(data, added))
    return package


def _change(package, name, change) -> None:
    part = package.parts[name]
    package.parts[name] = replace(part, data=change(part.data))
