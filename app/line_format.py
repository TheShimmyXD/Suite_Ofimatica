"""Cambia el formato de filas y columnas enteras, como Excel al elegirlas por su encabezado."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from app.book_content import BookContent
from app.line_sizes import MAX_ROWS_AT_ONCE, known_rows, lines_change, with_fitted_rows
from domain.sheets.cells import ColumnFormat, RowFormat
from domain.sheets.editing import EditError
from domain.sheets.formatting import (
    Edge,
    FormatChange,
    NumberFormat,
    new_style,
    reformatted_runs,
    without_side,
)
from domain.sheets.history import Change
from domain.sheets.lines import (
    LineState,
    changed_columns,
    column_parts,
    defaults_of,
    has_whole_columns,
)
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.row_height import border_pixels
from domain.sheets.styles import CellStyle

MAX_CELLS = 100_000
Spot = tuple[int, int]
_OPPOSITE = {
    Edge.LEFT: ("right", 0, -1),
    Edge.RIGHT: ("left", 0, 1),
    Edge.TOP: ("bottom", -1, 0),
    Edge.BOTTOM: ("top", 1, 0),
}


def format_lines(
    content: BookContent, index: int, area: Area, change: FormatChange, number: NumberFormat | None
) -> Change:
    """
    Cada posición queda con lo que tenía más el cambio. La fila o la columna guarda el suyo, y
    reciben una celda propia las que no se verían igual: los cruces de una fila con estilo y una
    columna con otro. Una combinada que se sale de lo elegido no cambia, como en Excel.
    """
    job = _LineFormat(content, index, area, change, number)
    return job.run()


class _LineFormat:
    def __init__(
        self,
        content: BookContent,
        index: int,
        area: Area,
        change: FormatChange,
        number: NumberFormat | None,
    ) -> None:
        self._content, self._index, self._area = content, index, area
        self._change, self._number = change, number
        self._sheet, self._styles = content.sheet(index), content.info.styles
        self._by_columns = has_whole_columns(area)
        # Las que quedan como están: las combinadas que no caben enteras.
        self._kept = [item for item in self._sheet.merged_in(area) if not area.contains(item)]

    def run(self) -> Change:
        sheet, content, index = self._sheet, self._content, self._index
        columns = self._new_columns()
        rows = self._new_rows(columns)
        found = {}
        for spot in self._spots(columns):
            wanted = self._wanted(*spot)
            if sheet.cell(*spot) is not None:
                if wanted != self._look(*spot):
                    found[spot] = wanted
            elif wanted != self._band_look(columns, rows, *spot):
                found[spot] = wanted

        near = {row + step for row, _ in found for step in (-1, 0, 1)} - {0}
        borders = {}
        if self._change.borders is not None:
            borders = {row: border_pixels(sheet, row, self._styles) for row in near}
        before, after = content.restyle(index, found)
        self._change_runs(before, after)
        made = content.made(index, before, after, {})
        state = LineState(
            self._numbered(columns),
            defaults_of(sheet),
            {
                row: replace(item, style=self._number_of(row, style))
                for row, (item, style) in rows.items()
            },
        )
        made = lines_change(content, index, self._area, state, made)
        if self._changes_height():
            made = with_fitted_rows(content, made, self._rows_to_fit(rows, before))
        elif borders:
            heights = content.shift_rows(index, borders)
            new = {row: sheet.row_formats.get(row, RowFormat()).height for row in heights}
            made = replace(
                made,
                before=replace(made.before, heights=heights),
                after=replace(made.after, heights=new),
            )
        return made

    def _changes_height(self) -> bool:
        change = self._change
        return not (change.font is None and change.size is None and change.wrap is None)

    def _rows_to_fit(self, rows: dict, before: dict) -> set[int]:
        """Por columnas, todas las que la hoja nombra: la letra de la columna cuenta en cada una."""
        if self._by_columns:
            return {*known_rows(self._content, self._index)}
        return {*rows} | {row for row, _ in before}

    def _look(self, row: int, column: int) -> CellStyle:
        return self._styles[self._sheet.style_at(row, column)]

    def _changed(self, old: CellStyle, row: int, column: int) -> CellStyle:
        return new_style(old, self._change, self._number, self._area, row, column)

    def _wanted(self, row: int, column: int) -> CellStyle:
        """Cómo debe verse una posición de dentro del área, o pegada a ella."""
        old, area = self._look(row, column), self._area
        if any(item.overlaps(Area(row, column, row, column)) for item in self._kept):
            return old
        if area.top <= row <= area.bottom and area.left <= column <= area.right:
            return self._changed(old, row, column)
        for edge, (side, down, right) in _OPPOSITE.items():
            is_next = (
                (row == (area.top if down < 0 else area.bottom) + down)
                if down
                else (column == (area.left if right < 0 else area.right) + right)
            )
            if is_next and self._change.borders and edge in self._change.borders.edges:
                old = without_side(old, side)
        return old

    def _new_columns(self) -> list[tuple[ColumnFormat, CellStyle]]:
        """Los tramos de columnas que cambian y las vecinas que pierden un borde, con su estilo."""
        if not self._by_columns:
            return []
        area, found = self._area, []
        # Lejos de la primera y de la última fila: ahí solo cuentan los bordes de los lados.
        middle = MAX_ROW // 2
        first, last = max(area.left - 1, 1), min(area.right + 1, MAX_COLUMN)
        for part in column_parts(self._sheet, first, last):
            cuts = {part.first, area.left, area.left + 1, area.right, area.right + 1}
            starts = sorted(cut for cut in cuts if part.first <= cut <= part.last)
            for start, end in zip(starts, [*(s - 1 for s in starts[1:]), part.last], strict=True):
                piece = replace(part, first=start, last=end)
                old = self._styles[part.style or 0]
                is_inside = area.left <= start <= area.right
                new = self._changed(old, middle, start) if is_inside else old
                if not is_inside:
                    new = self._beside(old, start)
                found.append((piece, new))
        return found

    def _beside(self, old: CellStyle, line: int) -> CellStyle:
        """La fila o la columna de al lado, sin la línea que comparte con un borde que cambió."""
        borders, area = self._change.borders, self._area
        if borders is None:
            return old
        before, after = (Edge.LEFT, Edge.RIGHT) if self._by_columns else (Edge.TOP, Edge.BOTTOM)
        edge = before if line < (area.left if self._by_columns else area.top) else after
        return without_side(old, _OPPOSITE[edge][0]) if edge in borders.edges else old

    def _new_rows(self, columns: list) -> dict[int, tuple[RowFormat, CellStyle]]:
        """Las filas que cambian de estilo. Con toda la hoja elegida, las que ya tenían uno."""
        area, sheet = self._area, self._sheet
        formats = sheet.row_formats
        if self._by_columns:
            if area.right - area.left + 1 < MAX_COLUMN:
                return {}
            return {
                row: (item, self._changed(self._styles[item.style], row, MAX_COLUMN // 2))
                for row, item in formats.items()
                if item.style is not None
            }
        if area.bottom - area.top >= MAX_ROWS_AT_ONCE:
            raise EditError("Son demasiadas filas: se cambian hasta 100 000 a la vez.")
        # La que no tiene estilo toma el de las últimas columnas, que es el del resto de la hoja.
        tail = sheet.column_format(MAX_COLUMN)
        usual, found = (tail.style if tail else None) or 0, {}
        for row in range(max(area.top - 1, 1), min(area.bottom + 1, MAX_ROW) + 1):
            item = formats.get(row, RowFormat())
            old = self._styles[usual if item.style is None else item.style]
            if area.top <= row <= area.bottom:
                found[row] = item, self._changed(old, row, MAX_COLUMN // 2)
            elif item.style is not None and (new := self._beside(old, row)) != old:
                found[row] = item, new
        return found

    def _spots(self, columns: list) -> Iterator[Spot]:
        """Las posiciones que pueden necesitar una celda propia."""
        area, sheet = self._area, self._sheet
        near = Area(
            max(area.top - 1, 1), max(area.left - 1, 1),
            min(area.bottom + 1, MAX_ROW), min(area.right + 1, MAX_COLUMN),
        )  # fmt: skip
        found = {(row, column) for row, column, _ in sheet.cells_in(near)}
        for item in self._kept:
            inside = item.meeting(near)
            found |= {
                (row, column)
                for row in range(inside.top, inside.bottom + 1)
                for column in range(inside.left, inside.right + 1)
            }
        if self._by_columns:
            is_everything = area.right - area.left + 1 == MAX_COLUMN
            styled = [row for row, item in sheet.row_formats.items() if item.style is not None]
            if self._change.borders and self._change.borders.edges & {Edge.TOP}:
                styled.append(1)
            if not is_everything:
                self._check_count(len(styled) * (near.right - near.left + 1))
                found |= {(r, c) for r in styled for c in range(near.left, near.right + 1)}
        else:
            styled = [
                item for item in sheet.column_formats if item.style and item.last < MAX_COLUMN
            ]
            count = sum(item.last - item.first + 1 for item in styled)
            self._check_count(count * (near.bottom - near.top + 1))
            if self._change.borders and self._change.borders.edges & {Edge.LEFT}:
                found |= {(row, 1) for row in range(area.top, area.bottom + 1)}
            found |= {
                (row, column)
                for row in range(near.top, near.bottom + 1)
                for item in styled
                for column in range(item.first, item.last + 1)
            }
        yield from sorted(found)

    def _check_count(self, count: int) -> None:
        if count > MAX_CELLS:
            raise EditError("Son demasiadas celdas: el formato se cambia hasta en 100 000.")

    def _band_look(self, columns: list, rows: dict, row: int, column: int) -> CellStyle:
        """Cómo se vería una posición sin celda, con las filas y columnas ya cambiadas."""
        if row in rows:
            return rows[row][1]
        item = self._sheet.row_formats.get(row)
        if item is None or item.style is None:
            for part, style in columns:
                if part.first <= column <= part.last:
                    return style
        return self._styles[self._sheet.band_style(row, column)]

    def _numbered(self, columns: list) -> tuple[ColumnFormat, ...]:
        """Las columnas de la hoja con sus estilos nuevos ya puestos en el libro."""
        found = tuple(self._sheet.column_formats)
        for part, style in columns:
            number = self._content.add_style(part.style or 0, style)
            found = changed_columns(
                found,
                part.first,
                part.last,
                lambda item, number=number: replace(item, style=number or None),
            )
        return found

    def _number_of(self, row: int, style: CellStyle) -> int:
        base = self._sheet.row_formats.get(row, RowFormat()).style
        tail = self._sheet.column_format(MAX_COLUMN)
        usual = (tail.style if tail else None) or 0
        return self._content.add_style(usual if base is None else base, style)

    def _change_runs(self, before: dict, after: dict) -> None:
        """Los tramos de un texto llevan su propia letra: el cambio también les llega."""
        sheet, index = self._sheet, self._index
        for row, column, cell in [item for item in sheet.cells_in(self._area) if item[2].runs]:
            runs = reformatted_runs(cell.runs, self._change)
            if runs != cell.runs and (row, column) in after:
                sheet.rows[row][column] = after[row, column] = replace(cell, runs=runs)
                self._content.track(index, {(row, column): before[row, column]})
