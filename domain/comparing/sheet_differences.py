"""Lo que cambió en una hoja, cuando ya se sabe qué fila y qué columna es cada una."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from domain.comparing.differences import ChangeKind, Difference, StylePart
from domain.comparing.formula_references import MovedSheet, Sheets, is_moved_formula
from domain.comparing.version import SheetLines, Spot, style_key, value_key
from domain.formulas.cutting_rules import joined
from domain.sheets.cells import Cell, Sheet
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.styles import CellStyle

# Un cambio de formato: cómo era, cómo es y qué cambió. Los iguales y vecinos salen juntos.
_Look = tuple[int, int, tuple[StylePart, ...]]


@dataclass(frozen=True, slots=True)
class SheetsToCompare:
    """
    Una hoja en sus dos versiones. moved dice cómo se movió, home es su nombre viejo en minúsculas
    y styles, el formato de cada número de looks.
    """

    old: SheetLines
    new: SheetLines
    moved: MovedSheet
    home: str
    sheets: Sheets
    styles: Mapping[int, CellStyle]


def sheet_differences(both: SheetsToCompare) -> tuple[Difference, ...]:
    """Por filas, de arriba abajo en la versión nueva."""
    found = [*_lines(both), *_contents(both), *_formats(both), *_merged(both)]
    rows, columns = both.moved.rows, both.moved.columns

    def place(change: Difference) -> tuple[int, int, bool]:
        if change.new is not None:
            return change.new.top, change.new.left, change.kind is ChangeKind.FORMAT
        # Lo borrado va donde estaría.
        area = change.old
        return rows.start(area.top) or MAX_ROW, columns.start(area.left) or MAX_COLUMN, False

    return tuple(sorted(found, key=place))


def style_parts(old: CellStyle, new: CellStyle) -> tuple[StylePart, ...]:
    """En qué difieren dos formatos."""
    number = [
        (style.number_format, style.number_format_is_builtin, style.number_format_id)
        for style in (style_key(old), style_key(new))
    ]
    differs = {
        StylePart.NUMBER: number[0] != number[1],
        StylePart.FONT: old.font != new.font,
        StylePart.FILL: old.fill != new.fill,
        StylePart.BORDER: old.border != new.border,
        StylePart.ALIGNMENT: old.alignment != new.alignment,
        StylePart.PROTECTION: (old.is_locked, old.is_hidden) != (new.is_locked, new.is_hidden),
    }
    return tuple(part for part, is_other in differs.items() if is_other)


def _lines(both: SheetsToCompare) -> Iterator[Difference]:
    """Las filas y columnas insertadas y borradas."""
    rows, columns = both.moved.rows, both.moved.columns
    for first, last in rows.inserted():
        yield Difference(ChangeKind.LINES, None, _rows(first, last))
    for first, last in rows.removed():
        yield Difference(ChangeKind.LINES, _rows(first, last), None)
    for first, last in columns.inserted():
        yield Difference(ChangeKind.LINES, None, _columns(first, last))
    for first, last in columns.removed():
        yield Difference(ChangeKind.LINES, _columns(first, last), None)


def _paired(both: SheetsToCompare) -> Iterator[tuple[Spot, Spot]]:
    """Los sitios que están en las dos versiones y guardan una celda en alguna."""
    rows, columns = both.moved.rows, both.moved.columns
    for (row, column), _ in _cells(both.old.sheet):
        new = rows.line(row), columns.line(column)
        if None not in new:
            yield (row, column), new
    old_rows, old_columns = rows.inverted(), columns.inverted()
    for (row, column), _ in _cells(both.new.sheet):
        old = old_rows.line(row), old_columns.line(column)
        if None not in old and both.old.sheet.cell(*old) is None:
            yield old, (row, column)


def _cells(sheet: Sheet) -> Iterator[tuple[Spot, Cell]]:
    for row, cells in sheet.rows.items():
        for column, cell in cells.items():
            yield (row, column), cell


def _contents(both: SheetsToCompare) -> Iterator[Difference]:
    for old, new in _paired(both):
        kind = _content_change(both, old, new)
        if kind is not None:
            yield Difference(kind, _spot(old), _spot(new))


def _content_change(both: SheetsToCompare, old: Spot, new: Spot) -> ChangeKind | None:
    before, after = both.old.sheet.cell(*old), both.new.sheet.cell(*new)
    old_value, new_value = before and before.value, after and after.value
    old_formula, new_formula = both.old.formulas.get(old), both.new.formulas.get(new)
    if old_formula is None and new_formula is None:
        if value_key(old_value) == value_key(new_value):
            return None
        is_output = old in both.old.spilled and new in both.new.spilled
        return ChangeKind.RESULT if is_output else ChangeKind.VALUE
    if old_formula is None or new_formula is None or old_formula[0] is not new_formula[0]:
        return ChangeKind.FORMULA
    if not is_moved_formula(old_formula[1], new_formula[1], both.home, both.sheets):
        return ChangeKind.FORMULA
    if old_value is None or new_value is None:
        # Una fórmula que nadie calculó: su archivo no trae el resultado.
        return None
    return None if value_key(old_value) == value_key(new_value) else ChangeKind.RESULT


def _formats(both: SheetsToCompare) -> Iterator[Difference]:
    """Los cambios de formato, con los iguales y vecinos en un solo rango."""
    rows, columns = _row_looks(both), _column_looks(both)
    found: dict[_Look, list[Area]] = defaultdict(list)
    for (old_row, old_column), (row, column) in _paired(both):
        old, new = both.old.look(old_row, old_column), both.new.look(row, column)
        is_from_line = (
            (row in rows or column in columns)
            and old == both.old.band_look(old_row, old_column)
            and new == both.new.band_look(row, column)
        )
        parts = () if is_from_line else _parts(both, old, new)
        if StylePart.FONT not in parts and _runs_differ(both, (old_row, old_column), (row, column)):
            parts = (StylePart.FONT, *parts)
        if parts:
            found[old, new, parts].append(_spot((row, column)))
    for row, look in rows.items():
        found[look].append(_rows(row, row))
    for column, look in columns.items():
        found[look].append(_columns(column, column))
    back_rows, back_columns = both.moved.rows.inverted(), both.moved.columns.inverted()
    for (_, _, parts), areas in found.items():
        for area in joined(areas):
            top, bottom = back_rows.span(area.top, area.bottom)
            left, right = back_columns.span(area.left, area.right)
            yield Difference(ChangeKind.FORMAT, Area(top, left, bottom, right), area, parts)


def _parts(both: SheetsToCompare, old: int, new: int) -> tuple[StylePart, ...]:
    return () if old == new else style_parts(both.styles[old], both.styles[new])


def _runs_differ(both: SheetsToCompare, old: Spot, new: Spot) -> bool:
    """Si es el mismo texto con otra letra en alguno de sus tramos."""
    before, after = both.old.sheet.cell(*old), both.new.sheet.cell(*new)
    if before is None or after is None or before.runs == after.runs:
        return False
    return before.value == after.value


def _row_looks(both: SheetsToCompare) -> dict[int, _Look]:
    """Las filas de la versión nueva cuyo formato de fila entera cambió."""
    old, new = both.old, both.new
    before = {row: item.style or 0 for row, item in old.sheet.row_formats.items()}
    after = {row: item.style or 0 for row, item in new.sheet.row_formats.items()}
    back = both.moved.rows.inverted()
    lines = {*after, *(line for row in before if (line := both.moved.rows.line(row)) is not None)}
    pairs = ((row, back.line(row)) for row in lines)
    return _changed_lines(
        both,
        (
            (row, old.looks[before.get(was, 0)], new.looks[after.get(row, 0)])
            for row, was in pairs
            if was is not None
        ),
    )


def _column_looks(both: SheetsToCompare) -> dict[int, _Look]:
    """Lo mismo con las columnas."""
    old, new = both.old, both.new
    before, after = old.sheet.column_styles(), new.sheet.column_styles()
    if not before and not after:
        return {}
    back = both.moved.columns.inverted()
    pairs = ((column, back.line(column)) for column in range(1, MAX_COLUMN + 1))
    return _changed_lines(
        both,
        (
            (column, old.looks[_style_in(before, was)], new.looks[_style_in(after, column)])
            for column, was in pairs
            if was is not None
        ),
    )


def _style_in(styles: Sequence[tuple[int, int, int]], column: int) -> int:
    return next((style for first, last, style in styles if first <= column <= last), 0)


def _changed_lines(
    both: SheetsToCompare, lines: Iterable[tuple[int, int, int]]
) -> dict[int, _Look]:
    return {
        line: (old, new, parts) for line, old, new in lines if (parts := _parts(both, old, new))
    }


def _merged(both: SheetsToCompare) -> Iterator[Difference]:
    """Las celdas que se combinaron o se separaron."""
    rows, columns = both.moved.rows, both.moved.columns
    was = {}
    for area in both.old.sheet.merged:
        across = rows.span(area.top, area.bottom), columns.span(area.left, area.right)
        if None not in across:
            (top, bottom), (left, right) = across
            was[Area(top, left, bottom, right)] = area
    now = set(both.new.sheet.merged)
    gone = {area: old for area, old in was.items() if area not in now and not _is_spot(area)}
    back_rows, back_columns = rows.inverted(), columns.inverted()
    for area in sorted(now - set(was), key=lambda area: (area.top, area.left)):
        # Una combinada que creció o se achicó es un solo cambio.
        same = next((other for other in gone if other.overlaps(area)), None)
        across = back_rows.span(area.top, area.bottom), back_columns.span(area.left, area.right)
        if same is None and None in across:
            # Toda en filas o columnas nuevas.
            continue
        if same is not None:
            old = gone.pop(same)
        else:
            (top, bottom), (left, right) = across
            old = Area(top, left, bottom, right)
        yield Difference(ChangeKind.FORMAT, old, area, (StylePart.MERGED,))
    for area, old in gone.items():
        yield Difference(ChangeKind.FORMAT, old, area, (StylePart.MERGED,))


def _is_spot(area: Area) -> bool:
    return (area.top, area.left) == (area.bottom, area.right)


def _spot(spot: Spot) -> Area:
    return Area(*spot, *spot)


def _rows(first: int, last: int) -> Area:
    return Area(first, 1, last, MAX_COLUMN)


def _columns(first: int, last: int) -> Area:
    return Area(1, first, MAX_ROW, last)
