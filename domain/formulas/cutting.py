"""
Pone al día una fórmula cuando unas celdas se cortan y se pegan en otro sitio.

Al revés que al copiar, aquí cambian las fórmulas que las leían, también en otras hojas. Medido en
el Excel 2024 del autor (tests/fixtures/excel_copying.json).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from domain.formulas.moving import BROKEN, RX_REFERENCE, corner_of, quoted, sheets_of
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_letters, column_number


@dataclass(frozen=True, slots=True)
class Cut:
    """Las celdas de source, en la hoja sheet, pasan a target_sheet desde esa fila y columna."""

    source: Area
    sheet: str
    row: int
    column: int
    target_sheet: str

    @property
    def rows(self) -> int:
        return self.row - self.source.top

    @property
    def columns(self) -> int:
        return self.column - self.source.left

    @property
    def is_same_sheet(self) -> bool:
        return _same(self.sheet, self.target_sheet)

    @property
    def target(self) -> Area:
        return self.moved(self.source)

    def is_on_source(self, sheet: str) -> bool:
        return _same(sheet, self.sheet)

    def is_on_target(self, sheet: str) -> bool:
        return _same(sheet, self.target_sheet)

    def moved(self, area: Area) -> Area:
        rows, columns = self.rows, self.columns
        return Area(area.top + rows, area.left + columns, area.bottom + rows, area.right + columns)

    def area(self, area: Area, sheet: str) -> tuple[Area | None, str]:
        """
        Dónde queda un rango de esa hoja, y en cuál. None si todo él quedó tapado por lo pegado.

        Uno que solo se movió en parte sigue en su sitio, salvo que se haya ido una orilla o que lo
        pegado tape una y la sobrepase.
        """
        if self.is_on_source(sheet):
            if self.source.contains(area):
                return self.moved(area), self.target_sheet
            found = self._stretched(area)
            if found != area:
                return found, sheet
        if self.is_on_target(sheet):
            return self._uncovered(area), sheet
        return area, sheet

    def _uncovered(self, area: Area) -> Area | None:
        """El rango sin la orilla que tapa lo pegado, si pasa más allá de ella."""
        box = self.target
        if box.contains(area):
            return None
        if _is_whole(area):
            return area
        if box.left <= area.left and box.right >= area.right:
            if box.top < area.top <= box.bottom:
                return replace(area, top=box.bottom + 1)
            if box.top <= area.bottom < box.bottom:
                return replace(area, bottom=box.top - 1)
        if box.top <= area.top and box.bottom >= area.bottom:
            if box.left < area.left <= box.right:
                return replace(area, left=box.right + 1)
            if box.left <= area.right < box.right:
                return replace(area, right=box.left - 1)
        return area

    def _stretched(self, area: Area) -> Area:
        """El rango del que se cortó la primera o la última línea, o varias seguidas."""
        cut = self.source
        if _has_whole_columns(area) > _has_whole_columns(cut) or (
            _has_whole_rows(area) > _has_whole_rows(cut)
        ):
            return area
        is_covered = self.is_same_sheet and self.target.contains(area)
        if cut.left <= area.left and cut.right >= area.right:
            found = self._span(
                (area.top, area.bottom), (cut.top, cut.bottom), self.rows, self.columns, is_covered
            )
            return replace(area, top=found[0], bottom=found[1])
        if cut.top <= area.top and cut.bottom >= area.bottom:
            found = self._span(
                (area.left, area.right), (cut.left, cut.right), self.columns, self.rows, is_covered
            )
            return replace(area, left=found[0], right=found[1])
        return area

    def _span(
        self,
        lines: tuple[int, int],
        cut: tuple[int, int],
        step: int,
        aside: int,
        is_covered: bool,
    ) -> tuple[int, int]:
        """
        De qué línea a cuál va el rango. aside es lo que se movió hacia el otro lado; is_covered, si
        lo pegado tapa todo el rango.
        """
        first, last = lines
        gone = max(first, cut[0]), min(last, cut[1])
        if gone[0] > gone[1] or (gone[0] > first and gone[1] < last):
            return lines
        left = (gone[1] + 1, last) if gone[0] == first else (first, gone[0] - 1)
        if not self.is_same_sheet:
            return left
        new = gone[0] + step, gone[1] + step
        is_past = new[0] > last if gone[0] == first else new[1] < first
        if aside or (is_past and not is_covered):
            return lines
        return min(left[0], new[0]), max(left[1], new[1])


def cut_formula(
    text: str, cut: Cut, home: str | None, is_cut: bool = False, keeps_covered: bool = False
) -> str:
    """
    La fórmula tras cortar y pegar. home es la hoja donde estaba; None, un nombre del libro.

    is_cut dice si la fórmula iba entre lo cortado: sigue leyendo lo mismo desde su nuevo sitio.
    keeps_covered deja igual lo que leía las celdas tapadas, en vez de #REF!.
    """
    new_home = cut.target_sheet if is_cut else home

    def move(match: re.Match[str]) -> str:
        if not match["area"]:
            return match.group()
        named = sheets_of(match["book"]) if match["book"] else [home or ""]
        corners = [corner_of(corner) for corner in match["area"].split(":")]
        area = _area_of(corners)
        if len(named) > 1 or area is None:
            return match.group()
        if home is None and not all(_is_fixed(corner) for corner in corners):
            # Lo relativo de un nombre no apunta a una celda concreta.
            return match.group()
        found, sheet = cut.area(area, named[0])
        is_same = _same(sheet, named[0])
        if match["book"]:
            book = match["book"] if is_same else quoted(sheet)
        else:
            book = "" if new_home is None or _same(sheet, new_home) else quoted(sheet)
        if keeps_covered and is_same and found != area and not cut.is_on_source(sheet):
            return match.group()
        if found is None:
            return (match["book"] or "") + BROKEN
        return book + (match["area"] if found == area else _written(corners, area, found))

    return RX_REFERENCE.sub(move, text)


def _is_fixed(corner: tuple[str, str, str, str]) -> bool:
    fixed_column, letters, fixed_row, digits = corner
    return bool(fixed_column or not letters) and bool(fixed_row or not digits)


def _area_of(corners: list[tuple[str, str, str, str]]) -> Area | None:
    """None si es un nombre con forma de celda, como XYZ9."""
    columns = [column_number(corner[1]) for corner in corners if corner[1]] or [1, MAX_COLUMN]
    rows = [int(corner[3]) for corner in corners if corner[3]] or [1, MAX_ROW]
    if max(columns) > MAX_COLUMN or not 1 <= min(rows) <= max(rows) <= MAX_ROW:
        return None
    return Area(min(rows), min(columns), max(rows), max(columns))


def _written(corners: list[tuple[str, str, str, str]], old: Area, new: Area) -> str:
    """La referencia con sus $ y con sus esquinas en el orden en que estaban."""
    pieces = []
    for fixed_column, letters, fixed_row, digits in corners:
        if letters:
            at_left = column_number(letters) == old.left
            letters = column_letters(new.left if at_left else new.right)
        if digits:
            digits = str(new.top if int(digits) == old.top else new.bottom)
        pieces.append(f"{fixed_column}{letters}{fixed_row}{digits}")
    if len(pieces) == 2 and _is_whole(old) and not _is_whole(new):
        raise ValueError("una fila o columna entera no puede quedar a medias")
    return ":".join(pieces)


def _is_whole(area: Area) -> bool:
    return _has_whole_columns(area) or _has_whole_rows(area)


def _has_whole_columns(area: Area) -> bool:
    return (area.top, area.bottom) == (1, MAX_ROW)


def _has_whole_rows(area: Area) -> bool:
    return (area.left, area.right) == (1, MAX_COLUMN)


def _same(name: str, other: str) -> bool:
    return name.casefold() == other.casefold()
