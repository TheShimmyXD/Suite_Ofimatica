"""
Cambia el formato de un rango como lo hace Excel.

Medido en tests/fixtures/excel_formats.json, con el Excel 2024 del autor.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum

from domain.formats.file_code import LOCAL_FORMATS, to_local
from domain.formats.format_code import FormatError, parse_format
from domain.sheets.cells import Sheet, TextRun
from domain.sheets.editing import EditError
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.styles import (
    Alignment,
    Border,
    CellStyle,
    Color,
    ColorKind,
    Fill,
    Font,
    Side,
)

# Color de letra automático y celda sin relleno.
AUTOMATIC, NO_FILL = "auto", "none"
LINES = frozenset(
    ("thin", "medium", "thick", "double", "hair", "dotted", "dashed", "dashDot", "dashDotDot")
    + ("mediumDashed", "mediumDashDot", "mediumDashDotDot", "slantDashDot")
)
# El negro de las líneas y el fondo de un relleno liso, como los nombra Excel.
_BLACK, _BACK = Color(ColorKind.INDEXED, 64), Color(ColorKind.INDEXED, 64)
_ACROSS = {"general": None, "left": "left", "center": "center", "right": "right"}
_DOWN = {"top": "top", "center": "center", "bottom": None}
_MAX_INDENT, _MAX_FONT_NAME, _MAX_CODE = 250, 31, 255
_SMALLEST, _LARGEST = 1, 409
_RX_COLOR = re.compile(r"[0-9A-Fa-f]{6}")
# Excel nombra así la fecha corta del equipo, que es el formato 14.
_SAME_CODE = {"m/d/yyyy": "mm-dd-yy"}
# Los de moneda y millares tienen número fijo, pero Excel los escribe en el libro como propios.
_REGIONAL = {LOCAL_FORMATS[number]: number for number in (44, 43, 42, 41, 8, 7, 6, 5)}

Styles = dict[tuple[int, int], CellStyle]


class Edge(Enum):
    """Un borde del rango: los cuatro de fuera y las líneas de dentro."""

    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"
    INSIDE_H = "inside_h"
    INSIDE_V = "inside_v"


@dataclass(frozen=True, slots=True)
class BorderChange:
    """La línea que reciben esos bordes. line None los quita; color None es negro."""

    edges: frozenset[Edge]
    line: str | None = "thin"
    color: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FormatChange:
    """Lo que se cambia; None deja lo que tenía cada celda. Los colores van en RRGGBB."""

    font: str | None = None
    size: float | None = None
    bold: bool | None = None
    italic: bool | None = None
    strike: bool | None = None
    underline: bool | None = None
    # También AUTOMATIC.
    color: str | None = None
    # También NO_FILL.
    fill: str | None = None
    horizontal: str | None = None
    vertical: str | None = None
    # Cuántos pasos de sangría se suman o se quitan.
    indent: int = 0
    wrap: bool | None = None
    # El código como lo guarda el archivo: #,##0.00.
    number_format: str | None = None
    borders: BorderChange | None = None

    def check(self) -> None:
        """EditError si algo no se puede guardar: Excel no abriría el libro."""
        borders = self.borders
        if self.font is not None and not 1 <= len(self.font.strip()) <= _MAX_FONT_NAME:
            raise EditError("El nombre de la letra no es válido.")
        if self.size is not None and not _SMALLEST <= self.size <= _LARGEST:
            raise EditError(f"El tamaño de la letra va de {_SMALLEST} a {_LARGEST}.")
        if self.horizontal is not None and self.horizontal not in _ACROSS:
            raise EditError("La alineación horizontal no es válida.")
        if self.vertical is not None and self.vertical not in _DOWN:
            raise EditError("La alineación vertical no es válida.")
        if borders and borders.line is not None and borders.line not in LINES:
            raise EditError("El estilo del borde no es válido.")
        colors = [self.color if self.color != AUTOMATIC else None]
        colors += [self.fill if self.fill != NO_FILL else None, borders and borders.color]
        if any(color is not None and not is_color(color) for color in colors):
            raise EditError("El color no es válido.")
        if self.number_format is not None:
            _check_code(self.number_format)


@dataclass(frozen=True, slots=True)
class NumberFormat:
    number: int
    code: str
    is_builtin: bool


def find_number_format(
    code: str, own: dict[int, str], builtin: dict[int, str], first_own: int = 164
) -> NumberFormat:
    """El formato del libro con ese código; si no hay, uno propio con el número que sigue."""
    code = _SAME_CODE.get(code, code)
    regional = _REGIONAL.get(code)
    if regional is not None and own.get(regional, code) == code:
        return NumberFormat(regional, code, False)
    for formats, is_builtin in ((own, False), (builtin, True)):
        for number, known in formats.items():
            if known == code and (not is_builtin or number not in own):
                return NumberFormat(number, code, is_builtin)
    return NumberFormat(max(first_own - 1, *own) + 1 if own else first_own, code, False)


def grown_over_merged(sheet: Sheet, area: Area) -> Area:
    """El área que abarca enteras las combinadas que toca."""
    while True:
        areas = [area, *sheet.merged_in(area)]
        grown = Area(
            min(item.top for item in areas),
            min(item.left for item in areas),
            max(item.bottom for item in areas),
            max(item.right for item in areas),
        )
        if grown == area:
            return area
        area = grown


def reformatted(
    area: Area,
    style_at: Callable[[int, int], CellStyle],
    change: FormatChange,
    number: NumberFormat | None = None,
) -> Styles:
    """
    Los estilos que quedan distintos, por posición. number es el de change.number_format.

    Con bordes hay también celdas de fuera: al poner o quitar uno, la vecina pierde el suyo en
    esa misma línea.
    """
    found: Styles = {}
    for row in range(area.top, area.bottom + 1):
        for column in range(area.left, area.right + 1):
            old = style_at(row, column)
            new = new_style(old, change, number, area, row, column)
            if new != old:
                found[row, column] = new
    if change.borders is not None:
        found |= _neighbors(area, style_at, change.borders.edges)
    return found


def new_style(
    old: CellStyle,
    change: FormatChange,
    number: NumberFormat | None,
    area: Area,
    row: int,
    column: int,
) -> CellStyle:
    """El estilo de una posición del área con el cambio. De su sitio depende qué bordes lleva."""
    new = replace(
        old,
        font=_font(old.font, change),
        fill=_fill(old.fill, change.fill),
        alignment=_alignment(old.alignment, change),
    )
    if number is not None:
        new = replace(
            new,
            number_format_id=number.number,
            number_format=number.code,
            number_format_is_builtin=number.is_builtin,
        )
    if change.borders is not None:
        new = replace(new, border=_border(old.border, change.borders, area, row, column))
    return new


def without_side(old: CellStyle, side: str) -> CellStyle:
    """El mismo estilo sin el borde de ese lado (left, right, top o bottom)."""
    if getattr(old.border, side).style is None:
        return old
    return replace(old, border=replace(old.border, **{side: Side()}))


def reformatted_runs(runs: tuple[TextRun, ...], change: FormatChange) -> tuple[TextRun, ...]:
    """
    Los tramos de un texto tras cambiar la letra de su celda: lo que se cambia llega a todos y lo
    demás queda como estaba en cada uno (tests/fixtures/excel_status.json).
    """
    return tuple(replace(run, font=run.font and _font(run.font, change)) for run in runs)


def is_color(text: str) -> bool:
    """Si es un color escrito como RRGGBB."""
    return _RX_COLOR.fullmatch(text) is not None


def _check_code(code: str) -> None:
    try:
        if not code or len(code) > _MAX_CODE:
            raise FormatError("largo")
        parse_format(to_local(code))
    except FormatError as exc:
        raise EditError("El formato de número no es válido.") from exc


def _font(old: Font, change: FormatChange) -> Font:
    new = old
    if change.font is not None:
        new = replace(new, name=change.font.strip())
    if change.size is not None:
        new = replace(new, size=float(change.size))
    for name in ("bold", "italic", "strike"):
        if (value := getattr(change, name)) is not None:
            new = replace(new, **{name: value})
    if change.underline is not None and change.underline != bool(new.underline):
        new = replace(new, underline="single" if change.underline else None)
    if change.color is not None:
        new = replace(new, color=None if change.color == AUTOMATIC else _rgb(change.color))
    return new


def _fill(old: Fill, color: str | None) -> Fill:
    if color is None:
        return old
    if color == NO_FILL:
        is_empty = old.gradient is None and old.pattern in (None, "none")
        return old if is_empty else Fill("none")
    return Fill("solid", _rgb(color), _BACK)


def _alignment(old: Alignment, change: FormatChange) -> Alignment:
    new = old
    if change.horizontal is not None:
        new = replace(new, horizontal=_ACROSS[change.horizontal])
        if new.horizontal not in ("left", "right"):
            new = replace(new, indent=0)
    if change.indent:
        # La sangría necesita un lado: sin él, Excel alinea a la izquierda.
        has_side = new.horizontal in ("left", "right")
        steps = (new.indent if has_side else 0) + change.indent
        if has_side or steps > 0:
            side = new.horizontal if has_side else "left"
            new = replace(new, horizontal=side, indent=min(max(steps, 0), _MAX_INDENT))
    if change.vertical is not None:
        new = replace(new, vertical=_DOWN[change.vertical])
    if change.wrap is not None:
        new = replace(new, wrap=change.wrap)
    return new


def _border(old: Border, change: BorderChange, area: Area, row: int, column: int) -> Border:
    edges = change.edges
    touched = {
        "left": Edge.LEFT if column == area.left else Edge.INSIDE_V,
        "right": Edge.RIGHT if column == area.right else Edge.INSIDE_V,
        "top": Edge.TOP if row == area.top else Edge.INSIDE_H,
        "bottom": Edge.BOTTOM if row == area.bottom else Edge.INSIDE_H,
    }
    line = Side()
    if change.line is not None:
        line = Side(change.line, _BLACK if change.color is None else _rgb(change.color))
    return replace(old, **{side: line for side, edge in touched.items() if edge in edges})


def _neighbors(
    area: Area, style_at: Callable[[int, int], CellStyle], edges: frozenset[Edge]
) -> Styles:
    """Las celdas pegadas al área, sin la línea que comparten con un borde que se cambió."""
    rows, columns = range(area.top, area.bottom + 1), range(area.left, area.right + 1)
    places = {
        Edge.LEFT: ("right", [(row, area.left - 1) for row in rows]),
        Edge.RIGHT: ("left", [(row, area.right + 1) for row in rows]),
        Edge.TOP: ("bottom", [(area.top - 1, column) for column in columns]),
        Edge.BOTTOM: ("top", [(area.bottom + 1, column) for column in columns]),
    }
    found = {}
    for edge in edges & places.keys():
        side, spots = places[edge]
        for row, column in spots:
            if not (1 <= row <= MAX_ROW and 1 <= column <= MAX_COLUMN):
                continue
            old = style_at(row, column)
            if (new := without_side(old, side)) != old:
                found[row, column] = new
    return found


def _rgb(color: str) -> Color:
    return Color(ColorKind.RGB, f"FF{color.upper()}")
