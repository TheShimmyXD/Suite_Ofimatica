"""Las celdas de un rango como las pinta la ventana, con su formato condicional."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.cell_look import StyleView, bar_view, run_views, style_view
from app.conditional import Met
from app.desk_views import CellView
from app.workbooks import OpenWorkbook
from domain.conditional.rules import LookChange, changed_style
from domain.sheets.cell_text import cell_text
from domain.sheets.cells import Cell, CellError, Sheet, Value
from domain.sheets.display import column_pixels
from domain.sheets.editing import own_formula
from domain.sheets.entry import entry_text, formula_text
from domain.sheets.fonts import measure
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle

_NOTHING = Met()


def cell_views(
    book: OpenWorkbook, sheet: Sheet, area: Area, met: Mapping[tuple[int, int], Met]
) -> list[CellView]:
    """Las celdas con contenido, con un estilo propio o que cumplen una regla (met)."""
    info = book.info
    font = measure(info.normal_font)
    # Lo que se ve de un número depende del ancho, y en una combinada cuentan todas sus columnas.
    widths = {
        column: column_pixels(sheet, column, font) for column in range(area.left, area.right + 1)
    }
    merged = {
        (item.top, item.left): sum(
            column_pixels(sheet, column, font) for column in range(item.left, item.right + 1)
        )
        for item in sheet.merged_in(area)
    }
    # Muchas celdas cumplen las mismas reglas con el mismo estilo: se resuelve una vez.
    shown_styles: dict[tuple[int, Sequence[LookChange]], tuple[CellStyle, StyleView | None]] = {}

    def styled(number: int, looks: tuple[LookChange, ...]) -> tuple[CellStyle, StyleView | None]:
        if not looks:
            return info.styles[number], None
        found = shown_styles.get((number, looks))
        if found is None:
            style = changed_style(info.styles[number], looks)
            found = shown_styles[number, looks] = style, style_view(style, info.palette, font)
        return found

    def view(row: int, column: int, cell: Cell) -> CellView:
        rules = met.get((row, column), _NOTHING)
        style, look = styled(cell.style, rules.looks)
        width = merged.get((row, column), widths[column])
        shown = cell_text(cell.value, style, width, info.uses_1904_dates)
        # Un formato de número puede cambiar el texto: entonces los tramos ya no le sirven.
        runs = cell.runs if shown.text == cell.value else ()
        bar, text = None, shown.text
        if rules.bar is not None:
            bar = bar_view(*rules.bar, info.palette)
            text = text if rules.bar[0].shows_value else ""
        return CellView(
            row, column, text, _kind(cell.value), cell.style,
            info.palette.css_of_format(shown.color), shown.fill,
            run_views(runs, style, info.palette), look, bar,
        )  # fmt: skip

    found = {
        (row, column): cell
        for row, column, cell in sheet.cells_in(area)
        if cell.value is not None or cell.style
    }
    for row, column in met:
        # Una regla también se cumple en una celda que el archivo no guarda.
        cell = sheet.cell(row, column) or Cell(style=sheet.style_at(row, column))
        found.setdefault((row, column), cell)
    return [view(row, column, cell) for (row, column), cell in found.items()]


def typed_text(book: OpenWorkbook, sheet: Sheet, row: int, column: int) -> str:
    """Lo que habría que teclear para dejar la celda como está."""
    formula = own_formula(sheet, row, column)
    if formula is not None and formula.text:
        return formula_text(formula.text)
    cell = sheet.cell(row, column)
    style = book.info.styles[sheet.style_at(row, column)]
    return entry_text(cell.value if cell else None, style, book.info.uses_1904_dates)


def _kind(value: Value) -> str:
    if value is None:
        return "empty"
    if isinstance(value, bool):
        return "logical"
    if isinstance(value, float):
        return "number"
    return "error" if isinstance(value, CellError) else "text"
