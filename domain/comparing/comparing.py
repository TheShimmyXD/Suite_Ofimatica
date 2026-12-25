"""Compara dos versiones de un libro: qué hoja es cuál, qué líneas se movieron y qué cambió."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from domain.comparing.aligning import align, increasing
from domain.comparing.differences import Comparison, SheetChange, SheetChangeKind, SheetPair
from domain.comparing.formula_references import MovedSheet, moved_references
from domain.comparing.line_map import LineMap
from domain.comparing.looks import look_of
from domain.comparing.settling import Marks, settle
from domain.comparing.sheet_differences import SheetsToCompare, sheet_differences
from domain.comparing.version import Numbers, SheetLines, Version
from domain.sheets.cells import Sheet, Table
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

# Desde qué parecido una hoja con otro nombre es la misma.
_SAME_SHEET = 0.5
# Las filas se emparejan por columnas y las columnas por filas: se repite hasta que no cambie.
_ROUNDS = 3


@dataclass(slots=True)
class _Pair:
    """Una hoja de cada versión mientras se averigua qué línea es cuál."""

    old: int
    new: int
    before: SheetLines
    after: SheetLines
    rows: LineMap
    columns: LineMap


def compare_versions(old: Version, new: Version) -> Comparison:
    numbers = Numbers()
    looks = {numbers.of(look): look for look in map(look_of, (*old.styles, *new.styles))}
    old_looks = [numbers.of(look_of(style)) for style in old.styles]
    new_looks = [numbers.of(look_of(style)) for style in new.styles]
    before = [SheetLines(sheet, old_looks, numbers) for sheet in old.sheets]
    after = [SheetLines(sheet, new_looks, numbers) for sheet in new.sheets]
    matched = _match_sheets(old, new, before, after)
    pairs = [
        _Pair(a, b, before[a], after[b], *_match_lines(before[a], after[b]))
        for b, a in sorted((b, a) for a, b in matched.items())
    ]
    _settle_all(pairs, _moved_sheets(old, new, pairs), old)
    sheets = _moved_sheets(old, new, pairs)

    def compared(pair: _Pair) -> SheetPair:
        home = old.infos[pair.old].name.casefold()
        both = SheetsToCompare(pair.before, pair.after, sheets[home], home, sheets, looks)
        return SheetPair(pair.old, pair.new, pair.rows, pair.columns, sheet_differences(both))

    return Comparison(
        tuple(_sheet_changes(old, new, matched)), tuple(compared(pair) for pair in pairs)
    )


def _match_sheets(
    old: Version, new: Version, before: Sequence[SheetLines], after: Sequence[SheetLines]
) -> dict[int, int]:
    """Por su nombre y, las que quedan solas, por lo que tienen: se les cambió el nombre."""
    places = {info.name.casefold(): place for place, info in enumerate(new.infos)}
    found = {
        place: places[info.name.casefold()]
        for place, info in enumerate(old.infos)
        if info.name.casefold() in places
    }
    options = [
        (-_likeness(before[a], after[b], a == b), abs(a - b), a, b)
        for a, info in enumerate(old.infos)
        for b, other in enumerate(new.infos)
        if a not in found and b not in found.values() and info.has_cells == other.has_cells
    ]
    for unlike, _, a, b in sorted(options):
        if -unlike >= _SAME_SHEET and a not in found and b not in found.values():
            found[a] = b
    return found


def _likeness(old: SheetLines, new: SheetLines, is_same_place: bool) -> float:
    """Qué parte de lo escrito comparten. Dos hojas vacías solo son la misma en el mismo lugar."""
    if not old.items and not new.items:
        return float(is_same_place)
    shared = Counter(old.items.values()) & Counter(new.items.values())
    return shared.total() / max(len(old.items), len(new.items))


def _match_lines(old: SheetLines, new: SheetLines) -> tuple[LineMap, LineMap]:
    """Qué fila y qué columna de una versión es cuál en la otra."""
    columns = align(old.loose_columns(), new.loose_columns(), MAX_COLUMN)
    rows = _align_rows(old, new, columns)
    for _ in range(_ROUNDS):
        found = align(*_crossed(old, new, rows, by_columns=True), MAX_COLUMN)
        if found == columns:
            break
        columns = found
        rows = _align_rows(old, new, columns)
    return rows, columns


def _align_rows(old: SheetLines, new: SheetLines, columns: LineMap) -> LineMap:
    return align(*_crossed(old, new, columns, by_columns=False), MAX_ROW)


def _crossed(old: SheetLines, new: SheetLines, crossing: LineMap, *, by_columns: bool) -> tuple:
    """Las líneas de las dos versiones, solo con lo que cae en las que crossing empareja."""
    back = crossing.inverted()

    def shared(line: int) -> int | None:
        return None if back.line(line) is None else line

    return (
        old.lines(crossing.line, by_columns=by_columns),
        new.lines(shared, by_columns=by_columns),
    )


def _moved_sheets(old: Version, new: Version, pairs: Sequence[_Pair]) -> dict[str, MovedSheet]:
    return {
        old.infos[pair.old].name.casefold(): MovedSheet(
            new.infos[pair.new].name,
            pair.rows,
            pair.columns,
            _bodies(pair.before.sheet, pair.after.sheet),
        )
        for pair in pairs
    }


def _bodies(old: Sheet, new: Sheet) -> list[tuple[Area, Area]]:
    """Los datos de cada tabla que está en las dos versiones."""
    now: dict[str, Table] = {table.name.casefold(): table for table in new.tables}
    return [
        (table.body, now[table.name.casefold()].body)
        for table in old.tables
        if table.name.casefold() in now
    ]


def _settle_all(pairs: Sequence[_Pair], sheets: Mapping[str, MovedSheet], old: Version) -> None:
    """Pone en su sitio las líneas nuevas o borradas que tienen al lado otras iguales."""
    if all(len(pair.rows.runs) == len(pair.columns.runs) == 1 for pair in pairs):
        return
    row_marks: dict[str, Marks] = defaultdict(Counter)
    column_marks: dict[str, Marks] = defaultdict(Counter)
    for pair in pairs:
        home = old.infos[pair.old].name.casefold()
        for before, after in _formula_pairs(pair):
            for sheet, one, other in moved_references(before, after, home, sheets):
                for marks, was, now in (
                    (row_marks[sheet], one.rows, other.rows),
                    (column_marks[sheet], one.columns, other.columns),
                ):
                    if was.first and now.first:
                        marks[False, was.first, now.first] += 1
                        marks[True, was.last, now.last] += 1
        _mark_merged(pair, row_marks[home], column_marks[home])
    for pair in pairs:
        home = old.infos[pair.old].name.casefold()
        lines = _crossed(pair.before, pair.after, pair.columns, by_columns=False)
        rows = settle(pair.rows, *lines, row_marks[home], _same_looks(pair, by_columns=False))
        lines = _crossed(pair.before, pair.after, pair.rows, by_columns=True)
        pair.columns = settle(
            pair.columns, *lines, column_marks[home], _same_looks(pair, by_columns=True)
        )
        pair.rows = rows


def _mark_merged(pair: _Pair, row_marks: Marks, column_marks: Marks) -> None:
    """Las combinadas también se corrieron. Si se hizo o se quitó alguna, no se sabe cuál es cuál."""
    before, after = pair.before.sheet.merged, pair.after.sheet.merged
    if len(before) != len(after):
        return
    for was, now in zip(sorted(before, key=_corner), sorted(after, key=_corner), strict=True):
        row_marks[False, was.top, now.top] += 1
        row_marks[True, was.bottom, now.bottom] += 1
        column_marks[False, was.left, now.left] += 1
        column_marks[True, was.right, now.right] += 1


def _corner(area: Area) -> tuple[int, int]:
    return area.top, area.left


def _formula_pairs(pair: _Pair) -> Iterator[tuple[str, str]]:
    for (row, column), (_, text) in pair.before.formulas.items():
        spot = pair.rows.line(row), pair.columns.line(column)
        if spot in pair.after.formulas:
            yield text, pair.after.formulas[spot][1]


def _same_looks(pair: _Pair, *, by_columns: bool) -> Callable[[int, int], bool]:
    """Si una línea vieja y una nueva tienen el mismo formato y la misma medida."""
    before = _looks(pair.before, (pair.rows if by_columns else pair.columns).line, by_columns)
    after = _looks(pair.after, lambda line: line, by_columns)

    def is_same(old: int, new: int) -> bool:
        return before.get(old, {}) == after.get(new, {}) and (
            _size(pair.before.sheet, old, by_columns) == _size(pair.after.sheet, new, by_columns)
        )

    return is_same


def _size(sheet: Sheet, line: int, by_columns: bool) -> tuple[float | None, bool]:
    """El alto de una fila o el ancho de una columna, y si está oculta."""
    if by_columns:
        column = sheet.column_format(line)
        return (column.width, column.hidden) if column else (None, False)
    row = sheet.row_formats.get(line)
    return row.height if row else None, sheet.is_row_hidden(line)


def _looks(
    lines: SheetLines, crossing: Callable[[int], int | None], by_columns: bool
) -> dict[int, dict[int, int]]:
    """Por línea, el formato de cada celda que guarda."""
    found: dict[int, dict[int, int]] = defaultdict(dict)
    for row, cells in lines.sheet.rows.items():
        for column, cell in cells.items():
            line, across = (column, row) if by_columns else (row, column)
            place = crossing(across)
            if place is not None:
                found[line][place] = lines.looks[cell.style]
    return found


def _sheet_changes(old: Version, new: Version, matched: Mapping[int, int]) -> Iterator[SheetChange]:
    for place in range(len(old.infos)):
        if place not in matched:
            yield SheetChange(SheetChangeKind.REMOVED, place, None)
    pairs = sorted((b, a) for a, b in matched.items())
    in_order = {pairs[place] for place in increasing([a for _, a in pairs])}
    origins = dict(pairs)
    for place, info in enumerate(new.infos):
        if place not in origins:
            yield SheetChange(SheetChangeKind.ADDED, None, place)
            continue
        was = origins[place]
        before = old.infos[was]
        if before.name != info.name:
            yield SheetChange(SheetChangeKind.RENAMED, was, place)
        if (place, was) not in in_order:
            yield SheetChange(SheetChangeKind.MOVED, was, place)
        if before.visibility is not info.visibility:
            yield SheetChange(SheetChangeKind.VISIBILITY, was, place)
