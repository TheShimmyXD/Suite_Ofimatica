"""
Qué deja arrastrar el controlador de relleno, y Ctrl+D y Ctrl+J, como en Excel.

Un relleno es pegar lo elegido una y otra vez y, encima, los valores de las series que siguen.
Medido en tests/fixtures/excel_copying.json y, con ratón real, en excel_dragging.json.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from enum import Enum

from domain.formulas.moving import next_columns
from domain.sheets.cell_text import parsed_format
from domain.sheets.cells import Formula, Sheet
from domain.sheets.editing import EditError
from domain.sheets.formatting import grown_over_merged
from domain.sheets.pasting import Copied, Extra, Landing, PasteKind, PastePlan, planned_paste
from domain.sheets.references import Area
from domain.sheets.series import Moment, Seed, continue_series, moment_of
from domain.sheets.styles import CellStyle

NO_SERIES = "Con un filtro puesto se repite lo elegido: no se puede seguir una serie."
MERGED = "Para rellenar ahí, las combinadas deben tener el mismo tamaño."


class FillKind(Enum):
    """
    Lo que ofrece el menú del controlador. SERIES hace crecer también los números solos. OPPOSITE
    es arrastrar con Ctrl: copia, salvo un número solo, que crece.
    """

    NORMAL = "normal"
    COPY = "copy"
    SERIES = "series"
    FORMATS = "formats"
    NO_FORMATS = "no_formats"
    OPPOSITE = "opposite"

    @property
    def pasted(self) -> PasteKind:
        """Qué se pega de cada celda elegida."""
        if self is FillKind.FORMATS:
            return PasteKind.FORMATS
        return PasteKind.FORMULAS if self is FillKind.NO_FORMATS else PasteKind.ALL

    @property
    def extras(self) -> frozenset[Extra]:
        """
        Lo que va encima de las celdas. Sin formatos, al revés que al pegar, no todo se queda. Las
        notas nunca van.
        """
        if self is FillKind.NO_FORMATS:
            return frozenset((Extra.VALIDATIONS, Extra.LINKS))
        return self.pasted.extras - {Extra.NOTES}


def planned_fill(
    sheet: Sheet,
    source: Area,
    target: Area,
    styles: Sequence[CellStyle],
    kind: FillKind = FillKind.NORMAL,
    tables: Mapping[str, Sequence[str]] | None = None,
    *,
    is_filtered: bool = False,
) -> PastePlan:
    """
    Lo que deja arrastrar lo elegido (source) hasta target, que lo incluye y crece hacia un solo
    lado. tables son las columnas de cada tabla del libro. Con un filtro puesto (is_filtered) no
    hay series: se repite la primera fila o columna, solo en lo que se ve. EditError si no se puede.
    """
    is_down, is_back = _direction(source, target)
    if is_filtered:
        if kind is FillKind.SERIES:
            raise EditError(NO_SERIES)
        return planned_repeat(
            sheet, target, is_down=is_down, is_back=is_back, is_filtered=True, kind=kind.pasted
        )
    if kind is FillKind.OPPOSITE:
        kind = _opposite(sheet, source, styles)
    pairs = _pairs(source, target, is_down, is_back)
    plan = _pasted(sheet, pairs, kind.pasted, target)
    plan.landings = list(_landings(source, target, is_down, is_back))
    if kind is not FillKind.FORMATS:
        if kind is not FillKind.COPY:
            _continue(plan, sheet, source, target, styles, kind)
        if not is_down:
            _shift_columns(plan, source, tables or {})
    return plan


def left_out(source: Area, kept: Area) -> Area:
    """
    Lo que se borra al arrastrar el controlador hacia adentro hasta dejar kept; todo, si kept es lo
    mismo que lo elegido (source). EditError si kept no es su comienzo.
    """
    is_start = source.contains(kept) and (kept.top, kept.left) == (source.top, source.left)
    if not is_start or (kept.bottom < source.bottom and kept.right < source.right):
        raise EditError("Se borra desde el final de lo elegido, por filas o por columnas.")
    if kept == source:
        return source
    if kept.bottom < source.bottom:
        return replace(source, top=kept.bottom + 1)
    return replace(source, left=kept.right + 1)


def planned_repeat(
    sheet: Sheet,
    area: Area,
    *,
    is_down: bool,
    is_filtered: bool,
    is_back: bool = False,
    kind: PasteKind = PasteKind.ALL,
) -> PastePlan:
    """
    Ctrl+D (is_down) y Ctrl+J: la primera fila o columna de lo elegido, en todas las demás; si solo
    hay una, le llega la de arriba o la de la izquierda. Con un filtro, solo las filas que se ven.
    is_back repite la última, hacia arriba o hacia la izquierda.
    """
    rows = [(area.top, area.bottom)]
    if is_filtered:
        rows = list(_visible_rows(sheet, area))
        if not rows:
            raise EditError("Lo elegido está oculto por el filtro.")
    row, column = (rows[-1][1], area.right) if is_back else (rows[0][0], area.left)
    first = _with_lines(area, (row, row) if is_down else (column, column), is_down)
    is_line = _size(area, is_down) == 1
    source = _line_before(area, is_down) if is_line else grown_over_merged(sheet, first)
    pairs = []
    for top, bottom in rows:
        if is_down and is_back:
            pairs.append((source, replace(area, top=top, bottom=min(bottom, source.top - 1))))
        elif is_down:
            pairs.append((source, replace(area, top=max(top, source.bottom + 1), bottom=bottom)))
        elif is_back:
            there = Area(top, area.left, bottom, source.left - 1)
            pairs.append((replace(source, top=top, bottom=bottom), there))
        else:
            there = Area(top, source.right + 1, bottom, area.right)
            pairs.append((replace(source, top=top, bottom=bottom), there))
    # Lo que abarca la primera fila o columna ya está: no se copia sobre sí misma.
    pairs = [(source, there) for source, there in pairs if _size(there, is_down) > 0]
    if any(_size(target, is_down) % _size(source, is_down) for source, target in pairs):
        raise EditError(MERGED)
    return _pasted(sheet, pairs, kind, area)


def _opposite(sheet: Sheet, source: Area, styles: Sequence[CellStyle]) -> FillKind:
    """Qué hace arrastrar con Ctrl."""
    is_one = (source.top, source.left) == (source.bottom, source.right)
    cell = sheet.cell(source.top, source.left)
    if not is_one or cell is None:
        return FillKind.COPY
    seed = Seed(cell.value, cell.formula is not None, _moment(styles[cell.style]))
    return FillKind.SERIES if _is_number(seed) else FillKind.COPY


def _direction(source: Area, target: Area) -> tuple[bool, bool]:
    """Si se arrastra en vertical, y si es hacia arriba o a la izquierda."""
    grown = {
        (True, True): source.top - target.top,
        (True, False): target.bottom - source.bottom,
        (False, True): source.left - target.left,
        (False, False): target.right - source.right,
    }
    ways = [way for way, count in grown.items() if count]
    if min(grown.values()) < 0 or len(ways) != 1:
        raise EditError("Se rellena hacia un solo lado, a partir de lo elegido.")
    return ways[0]


def _pairs(source: Area, target: Area, is_down: bool, is_back: bool) -> list[tuple[Area, Area]]:
    """
    Qué se pega y dónde: lo elegido, las veces que quepa entero, y al final la parte que falte.
    """
    size = _size(source, is_down)
    whole, rest = divmod(_size(target, is_down) - size, size)
    first, last = (source.top, source.bottom) if is_down else (source.left, source.right)
    found = []
    if whole:
        there = (first - whole * size, first - 1) if is_back else (last + 1, last + whole * size)
        found.append((source, _with_lines(source, there, is_down)))
    if rest:
        away = -(whole + 1) * size if is_back else (whole + 1) * size
        part = (last - rest + 1, last) if is_back else (first, first + rest - 1)
        there = part[0] + away, part[1] + away
        found.append((_with_lines(source, part, is_down), _with_lines(source, there, is_down)))
    return found


def _landings(source: Area, target: Area, is_down: bool, is_back: bool) -> Iterator[Landing]:
    """
    De dónde sale lo que las celdas nuevas llevan encima: lo elegido, repetido desde la primera de
    ellas. Hacia atrás no es la celda de donde sale el contenido; así lo hace Excel.
    """
    size = _size(source, is_down)
    first, last = (source.top, source.bottom) if is_down else (source.left, source.right)
    start = (target.top if is_down else target.left) if is_back else last + 1
    end = first - 1 if is_back else (target.bottom if is_down else target.right)
    for place in range(start, end + 1, size):
        part = _with_lines(source, (first, first + min(size, end - place + 1) - 1), is_down)
        yield Landing(part, *((place, source.left) if is_down else (source.top, place)))


def _pasted(
    sheet: Sheet, pairs: list[tuple[Area, Area]], kind: PasteKind, chosen: Area
) -> PastePlan:
    """Todos los pegados en un solo plan. Las combinadas piden que haya uno solo y que encajen."""
    plan = PastePlan(chosen, list(sheet.merged))
    for source, target in pairs:
        touched = {*sheet.merged_in(source), *sheet.merged_in(target)}
        part = planned_paste(Copied(sheet, source), sheet, target, kind)
        if touched:
            fits = grown_over_merged(sheet, target) == target
            kept = set(sheet.merged_in(target)) <= {*part.merged, target}
            if len(pairs) > 1 or not fits or not kept:
                raise EditError(MERGED)
            plan.merged = part.merged
        plan.cells |= part.cells
        plan.landings += part.landings
    return plan


def _continue(
    plan: PastePlan,
    sheet: Sheet,
    source: Area,
    target: Area,
    styles: Sequence[CellStyle],
    kind: FillKind,
) -> None:
    """Cambia lo pegado por lo que sigue en la serie de su fila o su columna."""
    is_down, is_back = _direction(source, target)
    moments: dict[int, Moment | None] = {}
    lanes: dict[int, dict[int, Seed]] = {}
    for row, column, cell in sheet.cells_in(source):
        if cell.style not in moments:
            moments[cell.style] = _moment(styles[cell.style])
        seed = Seed(cell.value, cell.formula is not None, moments[cell.style])
        lane, place = (column, row - source.top) if is_down else (row, column - source.left)
        lanes.setdefault(lane, {})[place] = seed
    size = _size(source, is_down)
    # Un número solo se repite, salvo que sea el único número entre varias celdas elegidas.
    numbers = sum(_is_number(seed) for lane in lanes.values() for seed in lane.values())
    has_more = (source.top, source.left) != (source.bottom, source.right)
    grows = kind is FillKind.SERIES or (has_more and numbers == 1)
    first, last = (source.top, source.bottom) if is_down else (source.left, source.right)
    for lane, found in lanes.items():
        seeds = [found.get(place, Seed()) for place in range(size)]
        count = _size(target, is_down) - size
        filled = continue_series(seeds, count, backwards=is_back, lone_number_grows=grows)
        for step, item in enumerate(filled, 1):
            place = first - step if is_back else last + step
            spot = (place, lane) if is_down else (lane, place)
            cell = plan.cells.get(spot)
            if cell and cell.formula is None and cell.value != item.value:
                plan.cells[spot] = replace(cell, value=item.value, runs=())


def _moment(style: CellStyle) -> Moment | None:
    sections = parsed_format(style).numbers
    return moment_of(sections[0] if sections else None, style.number_format)


def _is_number(seed: Seed) -> bool:
    is_number = isinstance(seed.value, int | float) and not isinstance(seed.value, bool)
    return is_number and not seed.has_formula and seed.moment is None


def _shift_columns(plan: PastePlan, source: Area, tables: Mapping[str, Sequence[str]]) -> None:
    """Hacia un lado, lo que lee una columna de una tabla pasa a leer la siguiente."""
    width = source.right - source.left + 1
    for (row, column), cell in plan.cells.items():
        if cell and cell.formula:
            # Una columna por cada vez que se repite lo elegido, mida lo que mida.
            step = (column - source.left) // width
            text = next_columns(cell.formula.text, step, tables)
            plan.cells[row, column] = replace(cell, formula=Formula(text))


def _visible_rows(sheet: Sheet, area: Area) -> Iterator[tuple[int, int]]:
    """Las filas que se ven, por tramos seguidos: primera y última."""
    start = None
    for row in range(area.top, area.bottom + 2):
        is_visible = row <= area.bottom and not sheet.is_row_hidden(row)
        if is_visible and start is None:
            start = row
        elif not is_visible and start is not None:
            yield start, row - 1
            start = None


def _line_before(area: Area, is_down: bool) -> Area:
    place = area.top - 1 if is_down else area.left - 1
    if not place:
        raise EditError("No hay nada antes de lo elegido para copiar.")
    return _with_lines(area, (place, place), is_down)


def _with_lines(area: Area, lines: tuple[int, int], is_down: bool) -> Area:
    first, last = lines
    if is_down:
        return replace(area, top=first, bottom=last)
    return replace(area, left=first, right=last)


def _size(area: Area, is_down: bool) -> int:
    return area.bottom - area.top + 1 if is_down else area.right - area.left + 1
