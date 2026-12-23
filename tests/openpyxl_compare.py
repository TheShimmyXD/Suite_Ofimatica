"""
Compara un libro leído por nosotros con lo que lee openpyxl.

Solo devuelve qué se comparó y en qué hoja y celda difiere, nunca los valores: los libros
reales no deben salir en el informe de las pruebas.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import openpyxl
from openpyxl.styles.numbers import BUILTIN_FORMATS
from openpyxl.utils.datetime import CALENDAR_MAC_1904, CALENDAR_WINDOWS_1900, from_excel
from openpyxl.utils.escape import unescape

from app.workbooks import OpenWorkbook
from domain.sheets.cells import CellError, FormulaKind
from domain.sheets.references import column_letters
from domain.sheets.styles import CellStyle, Color, ColorKind, Fill, Side

# Los formatos por número son los de la norma; openpyxl trae otra redacción de los mismos.
NUMBER_FORMATS_OF_THE_NORM = range(37, 41)


def differences(path: Path, book: OpenWorkbook) -> list[str]:
    """Diferencias de todo el libro, como 'valor: hoja 2, B7'."""
    cached = openpyxl.load_workbook(path, data_only=True, rich_text=False)
    written = openpyxl.load_workbook(path)
    epoch = CALENDAR_MAC_1904 if book.info.uses_1904_dates else CALENDAR_WINDOWS_1900
    found = []
    if [s.name for s in book.info.sheets] != cached.sheetnames:
        found.append("nombres de hojas")
    styles: dict[tuple[int, int], bool] = {}
    for index, info in enumerate(book.info.sheets):
        theirs, formulas = cached[info.name], written[info.name]
        where = f"hoja {index + 1}"
        if info.visibility.value != theirs.sheet_state:
            found.append(f"visibilidad: {where}")
        sheet = book.sheet(index)
        for (row, column), other in theirs._cells.items():
            # En una celda vacía con un enlace, openpyxl pone el destino como si fuera su valor.
            own = sheet.cell(row, column)
            if other.hyperlink and (own is None or own.value is None):
                other._value = None
        merged_parts = {
            (row, column)
            for area in sheet.merged
            for row in range(area.top, area.bottom + 1)
            for column in range(area.left, area.right + 1)
            if (row, column) != (area.top, area.left)
        }
        merged_corners = {(area.top, area.left) for area in sheet.merged}
        for row, cells in sheet.rows.items():
            for column, cell in cells.items():
                # openpyxl vacía las celdas tapadas por una combinada y les cambia el borde.
                if (row, column) in merged_parts:
                    continue
                spot = f"{where}, {column_letters(column)}{row}"
                other = theirs.cell(row, column)
                if not same_value(cell.value, other.value, epoch):
                    found.append(f"valor: {spot}")
                if not same_formula(cell.formula, formulas.cell(row, column)):
                    found.append(f"fórmula: {spot}")
                key = (cell.style, other._style.__hash__())
                if key not in styles:
                    styles[key] = same_style(book.info.styles[cell.style], other)
                # Al abrir, openpyxl repinta el borde de la primera celda de una combinada.
                if (row, column) not in merged_corners and not same_border(
                    book.info.styles[cell.style], other
                ):
                    found.append(f"borde: {spot}")
                if not styles[key]:
                    found.append(f"estilo: {spot}")
        filled = sum(
            1
            for key, cell in theirs._cells.items()
            if cell.value not in (None, "") and key not in merged_parts
        )
        ours = sum(
            1
            for row, cells in sheet.rows.items()
            for column, cell in cells.items()
            if cell.value not in (None, "") and (row, column) not in merged_parts
        )
        if filled != ours:
            found.append(f"número de celdas con valor: {where}")
        if sorted(map(str, sheet.merged)) != sorted(r.coord for r in theirs.merged_cells.ranges):
            found.append(f"combinadas: {where}")
        found += [f"{what}: {where}" for what in size_differences(sheet, theirs)]
    return found


def same_value(ours, theirs, epoch) -> bool:
    if isinstance(ours, CellError):
        return ours.code == theirs
    if isinstance(theirs, dt.timedelta):
        return from_excel(ours, epoch, timedelta=True) == theirs
    if isinstance(theirs, dt.datetime | dt.date | dt.time):
        return from_excel(ours, epoch) == theirs
    if ours == "" and theirs is None:
        # Una fórmula que devolvió un texto vacío: openpyxl la da por vacía.
        return True
    if isinstance(ours, str) and isinstance(theirs, str):
        # openpyxl deja sin traducir los caracteres escritos como _x000D_.
        return ours == unescape(theirs)
    # bool es un int en Python: sin mirar el tipo, 1 y True serían iguales.
    return isinstance(ours, bool) == isinstance(theirs, bool) and ours == theirs


def same_formula(ours, cell) -> bool:
    # Un texto que empieza con = no es una fórmula: lo dice el tipo, no el contenido.
    if ours is None or cell.data_type != "f":
        return ours is None and cell.data_type != "f"
    theirs = cell.value
    if ours.kind is FormulaKind.ARRAY:
        # Una matricial sale de openpyxl como objeto, con su texto y su rango.
        return str(ours.area) == theirs.ref and f"={ours.text}" == theirs.text
    if ours.kind is FormulaKind.SHARED and not ours.text:
        # openpyxl la traduce a su celda; aquí eso se hace al calcular, no al leer.
        return isinstance(theirs, str) and theirs.startswith("=")
    return theirs == f"={ours.text}"


def same_style(ours: CellStyle, cell) -> bool:
    font, fill, alignment = cell.font, cell.fill, cell.alignment
    number_format = cell.number_format
    if ours.number_format_id in NUMBER_FORMATS_OF_THE_NORM:
        same_number = number_format == BUILTIN_FORMATS[ours.number_format_id]
    else:
        same_number = number_format == ours.number_format
    return (
        same_number
        and (ours.font.name, ours.font.size) == (font.name, font.sz)
        and (ours.font.bold, ours.font.italic) == (bool(font.b), bool(font.i))
        and (ours.font.strike, ours.font.underline) == (bool(font.strike), font.u)
        and same_color(ours.font.color, font.color)
        and same_fill(ours.fill, fill)
        and (ours.alignment.horizontal, ours.alignment.vertical)
        == (alignment.horizontal, alignment.vertical)
        and (ours.alignment.wrap, ours.alignment.shrink)
        == (bool(alignment.wrap_text), bool(alignment.shrink_to_fit))
        and (ours.alignment.indent, ours.alignment.rotation)
        == (alignment.indent, alignment.textRotation)
    )


def same_fill(ours: Fill, theirs) -> bool:
    if ours.gradient is not None:
        gradient = ours.gradient
        return (
            theirs.tagname == "gradientFill"
            and (gradient.kind, gradient.degrees) == (theirs.type, theirs.degree)
            and [position for position, _ in gradient.stops] == [s.position for s in theirs.stop]
            and all(
                same_color(color, stop.color)
                for (_, color), stop in zip(gradient.stops, theirs.stop, strict=True)
            )
        )
    # openpyxl escribe None donde el archivo dice "none", y pone un color donde no hay ninguno.
    return (
        theirs.tagname == "patternFill"
        and (ours.pattern or "none") == (theirs.patternType or "none")
        and (ours.foreground is None or same_color(ours.foreground, theirs.fgColor))
        and (ours.background is None or same_color(ours.background, theirs.bgColor))
    )


def same_border(ours: CellStyle, cell) -> bool:
    return all(
        same_side(getattr(ours.border, name), getattr(cell.border, name))
        for name in ("left", "right", "top", "bottom")
    )


def same_side(ours: Side, theirs) -> bool:
    if theirs is None:
        return ours == Side()
    return ours.style == theirs.style and same_color(ours.color, theirs.color)


def same_color(ours: Color | None, theirs) -> bool:
    if ours is None or theirs is None:
        return ours is None and theirs is None
    if ours.kind.value != theirs.type or ours.tint != theirs.tint:
        return False
    return ours.kind is ColorKind.AUTO or ours.value == theirs.value


def size_differences(sheet, theirs) -> list[str]:
    """Anchos, altos y lo oculto que no coincide."""
    found = []
    for row, row_format in sheet.row_formats.items():
        other = theirs.row_dimensions[row]
        if (row_format.height, row_format.hidden) != (other.ht, bool(other.hidden)):
            found.append(f"alto de la fila {row}")
    for item in sheet.column_formats:
        other = theirs.column_dimensions[column_letters(item.first)]
        same = (item.first, item.last, item.hidden) == (other.min, other.max, bool(other.hidden))
        if not same or (item.width is not None and item.width != other.width):
            found.append(f"ancho de la columna {item.first}")
    return found
