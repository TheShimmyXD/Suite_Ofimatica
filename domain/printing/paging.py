"""
Reparte una hoja en páginas, con los mismos cortes que Excel.

Las reglas se midieron en tests/fixtures/excel_pages.json. Aquí solo se trabaja con tamaños: qué
filas y columnas hay y cuánto miden lo decide quien llama.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from domain.printing.page_setup import PageSetup, dots, paper_dots

# Excel empieza lo impreso un poco después del margen, y ese trozo no lo usa.
INSET = 8
MIN_SCALE, FULL_SCALE = 10, 100


@dataclass(frozen=True, slots=True)
class Line:
    """Una fila o una columna a la vista: su número y lo que mide al 100 %."""

    number: int
    size: int


@dataclass(frozen=True, slots=True)
class Strip:
    """
    Las filas, o las columnas, de una página. repeated son las de título que van antes, y sizes,
    lo que mide cada una ya con la escala, en el mismo orden: primero las repetidas.
    """

    repeated: tuple[int, ...]
    numbers: tuple[int, ...]
    sizes: tuple[int, ...]

    @property
    def lines(self) -> tuple[int, ...]:
        return self.repeated + self.numbers

    @property
    def length(self) -> int:
        return sum(self.sizes)


@dataclass(frozen=True, slots=True)
class Page:
    """
    Una página: qué filas y columnas lleva y dónde empieza la primera celda en el papel. heads es
    el ancho y el alto de las franjas con los números de fila y las letras de columna; 0 sin ellas.
    """

    rows: Strip
    columns: Strip
    left: int
    top: int
    heads: tuple[int, int] = (0, 0)


@dataclass(frozen=True, slots=True)
class Lines:
    """Las filas, o las columnas, de un área. titles son las que se repiten, a la vista."""

    lines: Sequence[Line]
    titles: Sequence[Line]
    breaks: frozenset[int]


@dataclass(frozen=True, slots=True)
class Layout:
    """Las páginas de una hoja y la escala con que se imprimen, en porcentaje."""

    pages: tuple[Page, ...]
    scale: int


def lay_out(
    setup: PageSetup, areas: Sequence[tuple[Lines, Lines]], heads: tuple[int, int] = (0, 0)
) -> Layout:
    """
    areas lleva las filas y las columnas de cada área de impresión, en su orden. heads es lo que
    miden al 100 % las franjas de números y letras, que quitan sitio en todas las páginas.
    """
    if not setup.shows_headings:
        heads = (0, 0)
    room = _room(setup)
    scale = _scale(setup, areas, room, heads)
    heads = scaled(heads[0], scale), scaled(heads[1], scale)
    width, height = room[0] - heads[0], room[1] - heads[1]
    # Con un número fijo de páginas, los saltos puestos a mano en ese sentido no cuentan.
    across, down = setup.fit or (0, 0)
    pages: list[Page] = []
    for rows, columns in areas:
        row_strips = _strips(rows, scale, height, uses_breaks=not down)
        column_strips = _strips(columns, scale, width, uses_breaks=not across)
        if setup.goes_across_first:
            pairs = [(row, column) for row in row_strips for column in column_strips]
        else:
            pairs = [(row, column) for column in column_strips for row in row_strips]
        pages += [_page(setup, row, column, heads) for row, column in pairs]
    return Layout(tuple(pages), scale)


def scaled(size: int, scale: int) -> int:
    return (size * scale + FULL_SCALE // 2) // FULL_SCALE


def _room(setup: PageSetup) -> tuple[int, int]:
    """Lo que cabe en una página, a lo ancho y a lo alto."""
    (width, height), margins = paper_dots(setup), setup.margins
    return (
        width - dots(margins.left) - dots(margins.right) - INSET,
        height - dots(margins.top) - dots(margins.bottom) - INSET,
    )


def _scale(
    setup: PageSetup,
    areas: Sequence[tuple[Lines, Lines]],
    room: tuple[int, int],
    heads: tuple[int, int],
) -> int:
    """La escala de la hoja, o la mayor con que cabe en las páginas pedidas, sin agrandar."""
    if setup.fit is None:
        return setup.scale
    across, down = setup.fit

    def fits(scale: int) -> bool:
        width, height = (side - scaled(head, scale) for side, head in zip(room, heads, strict=True))
        return all(
            (not down or len(_strips(rows, scale, height, uses_breaks=False)) <= down)
            and (not across or len(_strips(columns, scale, width, uses_breaks=False)) <= across)
            for rows, columns in areas
        )

    return _largest(fits)


def _largest(fits: Callable[[int], bool]) -> int:
    """La mayor escala que cumple. Entre dos vecinas el redondeo puede invertirse: se mira de a una."""
    for scale in range(FULL_SCALE, MIN_SCALE, -1):
        if fits(scale):
            return scale
    return MIN_SCALE


def _strips(source: Lines, scale: int, room: int, *, uses_breaks: bool) -> list[Strip]:
    """
    Corta donde ya no cabe la siguiente o donde hay un salto. Se repiten los títulos que quedaron
    antes del comienzo de la página. Una línea más grande que la página va sola.
    """
    sizes = {line.number: scaled(line.size, scale) for line in (*source.lines, *source.titles)}
    breaks = sorted(source.breaks) if uses_breaks else []
    strips: list[Strip] = []
    repeated: tuple[int, ...] = ()
    numbers: list[int] = []
    used, before = 0, 0

    def close() -> None:
        lines = repeated + tuple(numbers)
        strips.append(Strip(repeated, tuple(numbers), tuple(sizes[line] for line in lines)))

    for line in source.lines:
        size = sizes[line.number]
        is_cut = False
        # Un salto en una fila oculta corta igual: basta con que quede entre las dos.
        while breaks and breaks[0] < line.number:
            is_cut = is_cut or breaks[0] >= before
            breaks.pop(0)
        if numbers and (is_cut or used + size > room):
            close()
            numbers = []
        if not numbers:
            repeated = tuple(one.number for one in source.titles if one.number < line.number)
            used = sum(sizes[number] for number in repeated)
        numbers.append(line.number)
        used, before = used + size, line.number
    if numbers:
        close()
    return strips


def _page(setup: PageSetup, rows: Strip, columns: Strip, heads: tuple[int, int]) -> Page:
    (width, height), margins = paper_dots(setup), setup.margins
    across, down = columns.length + heads[0], rows.length + heads[1]
    left = _start(width, dots(margins.left), dots(margins.right), across, setup.centers_across)
    top = _start(height, dots(margins.top), dots(margins.bottom), down, setup.centers_down)
    return Page(rows, columns, left + heads[0], top + heads[1], heads)


def _start(paper: int, before: int, after: int, length: int, is_centered: bool) -> int:
    """Centrada se cuenta desde el margen; si no, después del trozo que Excel no usa."""
    free = paper - before - after - length
    return before + free // 2 if is_centered and free > 0 else before + INSET
