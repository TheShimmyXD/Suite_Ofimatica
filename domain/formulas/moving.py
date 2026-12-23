"""
Pone al día una fórmula cuando las celdas, hojas o tablas que usa se mueven, se borran o cambian
de nombre.

Al revés que translate, que copia la fórmula a otra celda, aquí se corre también lo fijo ($).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence

from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_letters, column_number
from domain.sheets.shifting import Shift

BROKEN = "#REF!"

_CELL = r"\$?[A-Za-z]{1,3}\$?[0-9]{1,7}"
_NAME = r"[^\W\d][\w.]*"
# Una hoja sin comillas: Excel tampoco se las pone a un emoji ni a otros signos fuera del ASCII.
SHEET_NAME = r"[A-Za-z_\u0080-\U0010ffff][\w.\u0080-\U0010ffff]*"
_BRACKETS = r"\[(?:[^\[\]']|'.|\[(?:[^\[\]']|'.)*\])*\]"
_AREA = rf"(?:{_CELL}(?::{_CELL})?|\$?[A-Za-z]{{1,3}}:\$?[A-Za-z]{{1,3}}|\$?[0-9]{{1,7}}:\$?[0-9]{{1,7}})"
# En orden: lo que no se toca (textos y otros libros) va antes que las celdas. book es una hoja o
# varias seguidas (Hoja1:Hoja3), con comillas o sin ellas.
RX_REFERENCE = re.compile(
    rf"""
      (?P<keep> "(?:[^"]|"")*" | (?<![\w\]])\[\d+\][\w.:]*!(?:{_AREA}|[\w.\\?]+) | {_BRACKETS} )
    | (?P<book> (?: '(?:[^']|'')*' | {SHEET_NAME}(?::{SHEET_NAME})? ) ! )?
      (?P<area> {_AREA} ) (?![\w.(!\\?\[])
    | (?P<owner> '(?:[^']|'')*' | {SHEET_NAME}(?::{SHEET_NAME})? ) ! (?P<name> [\w.\\?]+ )
    | [\w.\\?]+
    """,
    re.VERBOSE,
)
# Lo que sin comillas sería una celda o un valor lógico.
_RX_NEEDS_QUOTES = re.compile(rf"{_CELL}|[Rr]\d*[Cc]\d*|[RrCc]|(?i:true|false)")
_RX_CORNER = re.compile(r"(\$?)([A-Za-z]*)(\$?)([0-9]*)")
_RX_TABLE = re.compile(
    rf"""(?P<keep>"(?:[^"]|"")*"|'(?:[^']|'')*'!?)|(?P<table>[\w.\\?]++)(?!!)(?P<part>{_BRACKETS})?"""
)
_RX_COLUMN = re.compile(r"\[((?:[^\[\]'#]|'.)(?:[^\[\]']|'.)*)\]")


def shift_formula(
    text: str, shift: Shift, sheet: str, home: str | None, only_fixed: bool = False
) -> str:
    """
    La fórmula tras correr las filas o columnas de sheet. home es la hoja donde está la fórmula.

    Lo borrado queda en #REF!. Una referencia a varias hojas no cambia, como en Excel. only_fixed
    es para los nombres del libro: lo relativo no apunta a una celda concreta.
    """

    def move(match: re.Match[str]) -> str:
        if not match["area"]:
            return match.group()
        named = sheets_of(match["book"]) if match["book"] else [home or ""]
        if len(named) > 1 or named[0].casefold() != sheet.casefold():
            return match.group()
        return (match["book"] or "") + _shift_area(match["area"], shift, only_fixed)

    return RX_REFERENCE.sub(move, text)


def drop_sheet(text: str, sheet: str, order: Sequence[str]) -> str:
    """
    La fórmula sin una hoja que se borra. order son las hojas de antes: si la borrada era la
    primera o la última de varias, su lugar lo toma la vecina.
    """
    names = [name.casefold() for name in order]
    gone = names.index(sheet.casefold())

    def drop(match: re.Match[str]) -> str:
        named = [name.casefold() for name in _named(match)]
        if names[gone] not in named:
            return match.group()
        if len(set(named)) == 1 or any(name not in names for name in named):
            return BROKEN
        return _without(match, sorted(names.index(name) for name in named), gone, order)

    return RX_REFERENCE.sub(drop, text)


def rename_sheet(text: str, old: str, new: str) -> str:
    """La fórmula con el nombre nuevo de una hoja, también si es de las que limitan varias."""

    def rename(match: re.Match[str]) -> str:
        named = _named(match)
        if old.casefold() not in [name.casefold() for name in named]:
            return match.group()
        found = [new if name.casefold() == old.casefold() else name for name in named]
        return quoted(":".join(found)) + (match["area"] or match["name"])

    return RX_REFERENCE.sub(rename, text)


def on_sheet(text: str, sheet: str) -> str:
    """La misma fórmula escrita desde otra hoja: lo que no decía su hoja, ahora la dice."""

    def name(match: re.Match[str]) -> str:
        if match["area"] is None or match["book"]:
            return match.group()
        return quoted(sheet) + match["area"]

    return RX_REFERENCE.sub(name, text)


def reorder_sheets(text: str, sheet: str, before: Sequence[str], after: Sequence[str]) -> str:
    """
    La fórmula tras mover una hoja. before y after son los nombres en orden.

    Hoja1:Hoja3 sigue igual y suma lo que quede en medio. Solo si la hoja movida es un extremo y
    pasa al otro lado del otro, su lugar lo toma la que era su vecina.
    """
    old = [name.casefold() for name in before]
    new = [name.casefold() for name in after]

    def reorder(match: re.Match[str]) -> str:
        named = [name.casefold() for name in _named(match)]
        if len(set(named)) < 2 or sheet.casefold() not in named or not set(named) <= set(old):
            return match.group()
        first, last = sorted(old.index(name) for name in named)
        if new.index(old[first]) < new.index(old[last]):
            return match.group()
        return _without(match, [first, last], old.index(sheet.casefold()), before)

    return RX_REFERENCE.sub(reorder, text)


def point_to_copy(text: str, sheet: str, copy: str) -> str:
    """
    La fórmula de una hoja en su copia: lo que decía de su hoja lo dice de la copia.

    Varias hojas con ella en un extremo quedan en #REF!, como en Excel.
    """

    def point(match: re.Match[str]) -> str:
        named = [name.casefold() for name in _named(match)]
        if sheet.casefold() not in named:
            return match.group()
        if len(set(named)) > 1:
            return BROKEN
        return quoted(copy) + (match["area"] or match["name"])

    return RX_REFERENCE.sub(point, text)


def uses_sheet(text: str, sheet: str, order: Sequence[str]) -> bool:
    """Si la fórmula nombra la hoja, o varias entre las que está."""
    names = [name.casefold() for name in order]
    place = names.index(sheet.casefold())
    for match in RX_REFERENCE.finditer(text):
        found = [names.index(n.casefold()) for n in _named(match) if n.casefold() in names]
        if found and min(found) <= place <= max(found):
            return True
    return False


def rename_table(text: str, old: str, new: str) -> str:
    def rename(match: re.Match[str]) -> str:
        if (match["table"] or "").casefold() != old.casefold():
            return match.group()
        return new + (match["part"] or "")

    return _RX_TABLE.sub(rename, text)


def drop_table(text: str, table: str, columns: Collection[str] | None = None) -> str:
    """La fórmula sin una tabla que se borra o, si se dan, sin esas columnas de ella."""
    gone = {name.casefold() for name in columns or ()}

    def drop(match: re.Match[str]) -> str:
        if (match["table"] or "").casefold() != table.casefold():
            return match.group()
        if columns is None:
            return BROKEN
        part = match["part"] or ""
        # Una sola columna va sin corchetes de dentro: Tabla1[Monto].
        found = _RX_COLUMN.findall(part[1:-1]) if part.startswith("[[") else [part[1:-1]]
        used = {re.sub("'(.)", r"\1", name).casefold() for name in found}
        return BROKEN if used & gone else match.group()

    return _RX_TABLE.sub(drop, text)


def next_columns(text: str, step: int, tables: Mapping[str, Sequence[str]]) -> str:
    """
    La fórmula al rellenarla hacia un lado: cada columna de una tabla pasa a la que está step más
    allá, y tras la última va la primera. Un rango de columnas no cambia. tables son las de cada
    tabla.
    """
    columns = {name.casefold(): list(titles) for name, titles in tables.items()}

    def move(match: re.Match[str]) -> str:
        titles, part = columns.get((match["table"] or "").casefold()), match["part"] or ""
        is_nested = part.startswith("[[")
        found = _RX_COLUMN.findall(part[1:-1] if is_nested else part)
        if not titles or len(found) != 1:
            return match.group()
        names = [title.casefold() for title in titles]
        name = re.sub("'(.)", r"\1", found[0]).casefold()
        if name not in names:
            return match.group()
        title = titles[(names.index(name) + step) % len(titles)]
        new = re.sub(r"([\[\]#'])", r"'\1", title)
        return match["table"] + part.replace(f"[{found[0]}]", f"[{new}]")

    return _RX_TABLE.sub(move, text)


def quoted(sheets: str) -> str:
    """El nombre de una hoja, o de varias seguidas, como va delante de una celda."""
    is_plain = all(
        re.fullmatch(_NAME, name) and not _RX_NEEDS_QUOTES.fullmatch(name)
        for name in sheets.split(":")
    )
    return f"{sheets}!" if is_plain else "'" + sheets.replace("'", "''") + "'!"


def relative_key(text: str, row: int, column: int) -> str:
    """
    La fórmula con lo relativo contado desde esa celda. Dos celdas con la misma clave tienen la
    misma fórmula, solo que copiada.
    """

    def count(match: re.Match[str]) -> str:
        if not match["area"]:
            return match.group()
        found = []
        for corner in match["area"].split(":"):
            fixed_column, letters, fixed_row, digits = corner_of(corner)
            if letters and not fixed_column:
                letters = f"<{column_number(letters) - column}>"
            if digits and not fixed_row:
                digits = f"<{int(digits) - row}>"
            found.append(f"{letters}|{digits}")
        return (match["book"] or "") + ":".join(found)

    return RX_REFERENCE.sub(count, text)


def relative_lines(text: str, by_columns: bool) -> set[int]:
    """Las filas (o columnas) que la fórmula nombra sin fijarlas."""
    found = set()
    for match in RX_REFERENCE.finditer(text):
        for corner in (match["area"] or "").split(":"):
            fixed_column, letters, fixed_row, digits = corner_of(corner)
            if by_columns and letters and not fixed_column:
                found.add(column_number(letters))
            elif not by_columns and digits and not fixed_row:
                found.add(int(digits))
    return found


def _named(match: re.Match[str]) -> list[str]:
    """Las hojas que lleva delante una celda o un nombre; ninguna si no lleva."""
    if match["book"]:
        return sheets_of(match["book"])
    return sheets_of(f"{match['owner']}!") if match["owner"] else []


def _without(match: re.Match[str], ends: list[int], gone: int, order: Sequence[str]) -> str:
    """Varias hojas, de ends[0] a ends[1], cuando una de las dos se va."""
    first, last = ends[0] + (ends[0] == gone), ends[1] - (ends[1] == gone)
    kept = order[first] if first == last else f"{order[first]}:{order[last]}"
    return quoted(kept) + (match["area"] or match["name"])


def sheets_of(book: str) -> list[str]:
    """Las hojas de 'Hoja 1'! o de Hoja1:Hoja3!. Las de otro libro no son de este."""
    name = book[:-1]
    if name.startswith("'"):
        name = name[1:-1].replace("''", "'")
    return name.split(":")


def corner_of(text: str) -> tuple[str, str, str, str]:
    """$B$5 -> $, B, $, 5. En una fila entera el signo queda en el tercer lugar."""
    fixed_column, letters, fixed_row, digits = _RX_CORNER.fullmatch(text).groups()
    return (
        ("", "", fixed_column, digits)
        if not letters
        else (fixed_column, letters, fixed_row, digits)
    )


def _shift_area(text: str, shift: Shift, only_fixed: bool) -> str:
    corners = [corner_of(corner) for corner in text.split(":")]
    index = 1 if shift.by_columns else 3
    if not all(corner[index] for corner in corners):
        # Una columna entera no cambia al mover filas, ni una fila entera al mover columnas.
        return text
    if any(corner[3] and not 1 <= int(corner[3]) <= MAX_ROW for corner in corners) or any(
        corner[1] and column_number(corner[1]) > MAX_COLUMN for corner in corners
    ):
        # Un nombre con forma de celda, como ABCD123 o XYZ9.
        return text
    if only_fixed and not all(corner[index - 1] for corner in corners):
        return text
    lines = [column_number(c[index]) if shift.by_columns else int(c[index]) for c in corners]
    found = shift.span(min(lines), max(lines))
    if found is None:
        return BROKEN
    if len(corners) > 1 and all(corner[1] and corner[3] for corner in corners):
        if grown := shift.grown_body(Area.parse(text.replace("$", ""))):
            found = shift.lines(grown)
        elif found == (1, shift.size):
            # Como Excel: de la primera a la última fila es la columna entera.
            keep = 2 if shift.by_columns else 0
            return ":".join("".join(corner[keep : keep + 2]) for corner in corners)
    ordered = found if lines[0] <= lines[-1] else found[::-1]
    pieces = []
    for corner, line in zip(corners, ordered, strict=False):
        moved = list(corner)
        moved[index] = column_letters(line) if shift.by_columns else str(line)
        pieces.append("".join(moved))
    return ":".join(pieces)
