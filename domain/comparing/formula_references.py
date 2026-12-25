"""Si una fórmula sigue siendo la misma después de que se movieran las celdas que usa."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache

from domain.comparing.line_map import LineMap
from domain.formulas.moving import RX_REFERENCE, corner_of, sheets_of
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_number

# Lo que ocupa el lugar de una referencia; no puede salir en una fórmula.
_SPOT = "\x00"


@dataclass(frozen=True, slots=True)
class Lines:
    """Las filas (o columnas) que nombra una referencia y cuáles llevan $. 0 es ninguna."""

    first: int = 0
    last: int = 0
    is_single: bool = True
    fixed: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Reference:
    """Una referencia. Sin sheets es de la hoja donde está la fórmula."""

    sheets: tuple[str, ...]
    rows: Lines = Lines()
    columns: Lines = Lines()


@dataclass(frozen=True, slots=True)
class FormulaParts:
    """La fórmula sin sus referencias, y ellas aparte y en orden."""

    frame: str
    references: tuple[Reference, ...]


@dataclass(frozen=True, slots=True)
class MovedSheet:
    """
    Una hoja que está en las dos versiones: cómo se llama en la nueva y cómo se movió. bodies son
    los datos de cada tabla, antes y ahora: al crecer la tabla, crece el rango que los abarca.
    """

    name: str
    rows: LineMap
    columns: LineMap
    bodies: Sequence[tuple[Area, Area]] = ()


# Las hojas de la versión vieja, por su nombre en minúsculas.
Sheets = Mapping[str, MovedSheet]


@lru_cache(maxsize=50_000)
def formula_parts(text: str) -> FormulaParts:
    found: list[Reference] = []

    def take(match: re.Match[str]) -> str:
        book = match["book"] or (f"{match['owner']}!" if match["owner"] else "")
        sheets = tuple(name.casefold() for name in sheets_of(book)) if book else ()
        if match["owner"]:
            found.append(Reference(sheets))
            return f"{_SPOT}!{match['name']}"
        reference = _reference(sheets, match["area"]) if match["area"] else None
        if reference is None:
            return match.group()
        found.append(reference)
        return f"{_SPOT}!" if book else _SPOT

    return FormulaParts(RX_REFERENCE.sub(take, text), tuple(found))


def is_moved_formula(old: str, new: str, home: str, sheets: Sheets) -> bool:
    """Si new es lo que queda de old al mover las celdas. home es la hoja de la fórmula vieja."""
    before, after = formula_parts(old), formula_parts(new)
    return before.frame == after.frame and all(
        _is_moved(one, other, home, sheets)
        for one, other in zip(before.references, after.references, strict=True)
    )


def moved_references(
    old: str, new: str, home: str, sheets: Sheets
) -> Iterator[tuple[str, Reference, Reference]]:
    """Cada referencia a una sola hoja con la que hoy está en su lugar, y su hoja en la vieja."""
    before, after = formula_parts(old), formula_parts(new)
    if before.frame != after.frame:
        return
    for one, other in zip(before.references, after.references, strict=True):
        sheet = one.sheets[0] if one.sheets else home
        if len(one.sheets) < 2 and _new_names(one, sheets) == other.sheets:
            yield sheet, one, other


def _is_moved(old: Reference, new: Reference, home: str, sheets: Sheets) -> bool:
    if _new_names(old, sheets) != new.sheets:
        return False
    sheet = sheets.get(old.sheets[0] if old.sheets else home)
    if len(old.sheets) > 1 or sheet is None:
        # Lo que nombra varias hojas no se corre al insertar en una de ellas.
        return (old.rows, old.columns) == (new.rows, new.columns)
    if (old.rows.fixed, old.columns.fixed) != (new.rows.fixed, new.columns.fixed):
        return False
    if not _lands(old.columns, new.columns, sheet.columns):
        return False
    return _lands(old.rows, new.rows, sheet.rows) or any(
        (old.rows.first, old.rows.last) == (before.top, before.bottom)
        and (new.rows.first, new.rows.last) == (after.top, after.bottom)
        and before.left <= old.columns.first <= old.columns.last <= before.right
        for before, after in sheet.bodies
    )


def _lands(old: Lines, new: Lines, moved: LineMap) -> bool:
    if (old.is_single, bool(old.first)) != (new.is_single, bool(new.first)):
        return False
    if not old.first:
        return True
    if old.is_single:
        return moved.line(old.first) == new.first
    return moved.span(old.first, old.last) == (new.first, new.last)


def _new_names(old: Reference, sheets: Sheets) -> tuple[str, ...]:
    return tuple(sheets[name].name.casefold() if name in sheets else name for name in old.sheets)


def _reference(sheets: tuple[str, ...], text: str) -> Reference | None:
    """None si solo tiene la forma de una celda, como el nombre ABCD123."""
    corners = [corner_of(corner) for corner in text.split(":")]
    rows = [int(corner[3] or 0) for corner in corners]
    columns = [column_number(corner[1]) for corner in corners]
    if max(rows) > MAX_ROW or max(columns) > MAX_COLUMN:
        return None
    return Reference(
        sheets,
        _lines(rows, [corner[2] for corner in corners], MAX_ROW),
        _lines(columns, [corner[0] for corner in corners], MAX_COLUMN),
    )


def _lines(numbers: Sequence[int], fixed: Sequence[str], size: int) -> Lines:
    if (min(numbers), max(numbers)) == (1, size):
        # Al correr B1:B1048576, Excel la escribe como B:B.
        return Lines(is_single=False, fixed=("", ""))
    return Lines(min(numbers), max(numbers), len(numbers) == 1, tuple(fixed))
