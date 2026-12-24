"""Cambia el ancho, el alto y la visibilidad de filas y columnas enteras, y las autoajusta."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from app.book_content import BookContent
from domain.sheets.autofit import fitted_pixels, longest_line
from domain.sheets.cell_text import cell_text
from domain.sheets.cells import ColumnFormat, RowFormat
from domain.sheets.display import (
    column_pixels,
    default_row_pixels,
    indent_pixels,
    pixels_height,
)
from domain.sheets.editing import EditError
from domain.sheets.fonts import measure
from domain.sheets.history import Change, Snapshot
from domain.sheets.lines import (
    MAX_WIDTH,
    LineState,
    changed_columns,
    defaults_of,
    has_whole_columns,
    has_whole_rows,
    pixels_width,
    shown_height,
    shown_width,
    typed_height,
    typed_width_pixels,
)
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

if TYPE_CHECKING:
    from app.workbooks import OpenWorkbook

# Tantas filas a la vez, como en el formato: cada una queda escrita en el archivo.
MAX_ROWS_AT_ONCE = 100_000
_TALLEST = 546
# Ancho de sobra para que un número se vea entero.
_ROOMY = 10_000


@dataclass(frozen=True, slots=True)
class LineSize:
    """
    Una medida nueva: en píxeles, como al arrastrar, o escrita (typed), en caracteres o en puntos.
    fits es autoajustar, y hidden, ocultar o mostrar. Solo una. of_rows dice si es de las filas: con
    toda la hoja elegida, el área no lo dice. hides_next es cuántas de las que siguen quedan
    ocultas: al arrastrar un borde más atrás de su comienzo, la línea donde cae se queda con esos
    píxeles y las que se pasaron se ocultan.
    """

    pixels: int | None = None
    typed: float | None = None
    fits: bool = False
    hidden: bool | None = None
    of_rows: bool = False
    hides_next: int = 0

    def check(self) -> None:
        given = [
            self.pixels is not None,
            self.typed is not None,
            self.fits,
            self.hidden is not None,
        ]
        if sum(given) != 1:
            raise EditError("Falta decir una sola medida para las filas o las columnas.")
        if self.pixels is not None and self.pixels < 0:
            raise EditError("La medida no puede ser negativa.")
        if self.hides_next and (self.pixels is None or not 0 < self.hides_next < MAX_ROWS_AT_ONCE):
            raise EditError("Solo al arrastrar se ocultan las filas o columnas que siguen.")


def resize_lines(content: BookContent, index: int, area: Area, size: LineSize) -> Change:
    """area son filas o columnas enteras. EditError si la medida no la admite Excel."""
    size.check()
    content.check_has_cells(index)
    if size.hides_next:
        return _dragged_back(content, index, area, size)
    if size.of_rows and has_whole_rows(area):
        return _resize_rows(content, index, area, size)
    if not size.of_rows and has_whole_columns(area):
        return _resize_columns(content, index, area, size)
    raise EditError("Se cambian filas o columnas enteras.")


def shown_size(book: OpenWorkbook, index: int, line: int, of_rows: bool) -> float:
    """El ancho en caracteres de una columna, o el alto en puntos de una fila; 0 si está oculta."""
    sheet, font = book.sheet(index), measure(book.info.normal_font)
    if not of_rows:
        return shown_width(column_pixels(sheet, line, font), font)
    if sheet.is_row_hidden(line):
        return 0.0
    height = sheet.row_formats.get(line, RowFormat()).height
    return shown_height(
        pixels_height(default_row_pixels(sheet, font)) if height is None else height
    )


def lines_change(
    content: BookContent, index: int, area: Area, state: LineState, change: Change | None = None
) -> Change:
    """Deja así las filas y columnas, y anota cómo estaban junto con lo de change."""
    before = content.line_state(index, state.rows)
    content.set_lines(index, state)
    if change is None:
        change = Change(index, Snapshot({}), Snapshot({}))
    return replace(
        change,
        before=replace(change.before, lines=before),
        after=replace(change.after, lines=state),
        area=area,
    )


def known_rows(content: BookContent, index: int) -> list[int]:
    """Las filas de las que la hoja dice algo."""
    sheet = content.sheet(index)
    return sorted({*sheet.rows, *sheet.row_formats})


def _dragged_back(content: BookContent, index: int, area: Area, size: LineSize) -> Change:
    """La medida de area y, ocultas, las hides_next que siguen: un solo cambio."""
    next_ones = (
        Area(area.bottom + 1, 1, area.bottom + size.hides_next, MAX_COLUMN)
        if size.of_rows
        else Area(1, area.right + 1, MAX_ROW, area.right + size.hides_next)
    )
    if next_ones.bottom > MAX_ROW or next_ones.right > MAX_COLUMN:
        raise EditError("La hoja no tiene tantas filas o columnas.")
    kept = resize_lines(content, index, area, replace(size, hides_next=0))
    hidden = resize_lines(content, index, next_ones, LineSize(hidden=True, of_rows=size.of_rows))
    before, after = kept.before.lines, hidden.after.lines
    rows_before = {**kept.before.lines.rows, **hidden.before.lines.rows}
    rows_after = {**kept.after.lines.rows, **hidden.after.lines.rows}
    whole = Area(area.top, area.left, next_ones.bottom, next_ones.right)
    return Change(
        index,
        Snapshot({}, lines=replace(before, rows=rows_before)),
        Snapshot({}, lines=replace(after, rows=rows_after)),
        whole,
    )


def _resize_columns(content: BookContent, index: int, area: Area, size: LineSize) -> Change:
    sheet, font = content.sheet(index), measure(content.info.normal_font)
    defaults, is_everything = defaults_of(sheet), has_whole_rows(area)
    if size.fits:
        wanted = _fitted_columns(content, index, area)
        columns = tuple(sheet.column_formats)
        for column, pixels in wanted.items():
            width = pixels_width(pixels, font)
            columns = changed_columns(
                columns, column, column,
                lambda item, width=width: replace(item, width=width, hidden=False, fits=True),
            )  # fmt: skip
        return lines_change(content, index, area, LineState(columns, defaults))
    pixels = size.pixels if size.typed is None else typed_width_pixels(size.typed, font)
    if size.hidden is not None or pixels == 0:
        is_hidden = size.hidden is not False

        def change(item: ColumnFormat) -> ColumnFormat:
            # Un ancho de 0 es el que Excel le escribe a la que no tenía uno propio.
            return replace(item, hidden=is_hidden, width=item.width or None)

    else:
        width = pixels_width(min(pixels, typed_width_pixels(MAX_WIDTH, font)), font)
        if is_everything:
            defaults = replace(defaults, column_width=width)

        def change(item: ColumnFormat) -> ColumnFormat:
            own = None if is_everything else width
            return replace(item, width=own, hidden=False, fits=False)

    columns = changed_columns(sheet.column_formats, area.left, area.right, change)
    return lines_change(content, index, area, LineState(columns, defaults))


def _fitted_columns(content: BookContent, index: int, area: Area) -> dict[int, int]:
    """Los píxeles que pide cada columna que tiene algo escrito. Las combinadas no cuentan."""
    sheet, info, found = content.sheet(index), content.info, {}
    normal, merged = measure(info.normal_font), sheet.merged_in(area)
    covered = {(item.top, item.left) for item in merged}
    for row, column, cell in sheet.cells_in(area):
        if cell.value in (None, "") or (row, column) in covered:
            continue
        style = info.styles[cell.style]
        shown = cell_text(cell.value, style, _ROOMY, info.uses_1904_dates).text
        is_number = isinstance(cell.value, float) and style.number_format == "General"
        if style.alignment.wrap and isinstance(cell.value, str):
            room = column_pixels(sheet, column, normal)
            pixels = longest_line(shown, style.font, room)
        else:
            pixels = fitted_pixels(shown, style.font, is_general=is_number)
        pixels += indent_pixels(style, normal)
        found[column] = max(found.get(column, 0), pixels)
    widest = typed_width_pixels(MAX_WIDTH, normal)
    return {column: min(pixels, widest) for column, pixels in found.items()}


def _resize_rows(content: BookContent, index: int, area: Area, size: LineSize) -> Change:
    sheet, defaults = content.sheet(index), defaults_of(content.sheet(index))
    known = known_rows(content, index)
    if has_whole_columns(area):
        rows = known
    elif area.bottom - area.top >= MAX_ROWS_AT_ONCE:
        raise EditError("Son demasiadas filas: se cambian hasta 100 000 a la vez.")
    elif size.fits or size.hidden is False:
        # De una fila de la que la hoja no dice nada no hay nada que quitar.
        rows = [row for row in known if area.top <= row <= area.bottom]
        if sheet.rows_hidden_by_default:
            rows = list(range(area.top, area.bottom + 1))
    else:
        rows = list(range(area.top, area.bottom + 1))
    olds = {
        row: sheet.row_formats.get(row, RowFormat(hidden=sheet.is_row_hidden(row))) for row in rows
    }
    height = None if size.typed is None else typed_height(size.typed)
    if size.pixels is not None:
        height = pixels_height(min(size.pixels, _TALLEST))
    if size.fits:
        news = {row: replace(old, is_fixed=False, hidden=False) for row, old in olds.items()}
    elif size.hidden is not None or height == 0:
        is_hidden = size.hidden is not False
        news = {row: replace(old, hidden=is_hidden) for row, old in olds.items()}
        if has_whole_columns(area):
            defaults = replace(defaults, rows_hidden=is_hidden)
    else:
        news = {
            row: replace(old, height=height, is_fixed=True, hidden=False)
            for row, old in olds.items()
        }
        if has_whole_columns(area):
            defaults = replace(defaults, row_height=height, rows_fit_font=False, rows_hidden=False)
    if size.fits and has_whole_columns(area):
        defaults = replace(defaults, rows_hidden=False)
    change = lines_change(
        content, index, area, LineState(tuple(sheet.column_formats), defaults, news)
    )
    return with_fitted_rows(content, change, rows) if size.fits else change


def with_fitted_rows(content: BookContent, change: Change, rows: Collection[int]) -> Change:
    """El mismo cambio, con esas filas ajustadas a su texto."""
    heights = content.refit(change.sheet, sorted(rows))
    sheet = content.sheet(change.sheet)
    new = {row: sheet.row_formats.get(row, RowFormat()).height for row in heights}
    return replace(
        change,
        before=replace(change.before, heights={**change.before.heights, **heights}),
        after=replace(change.after, heights={**change.after.heights, **new}),
    )
