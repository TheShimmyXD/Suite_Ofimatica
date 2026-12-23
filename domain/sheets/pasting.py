"""Qué celdas y combinadas deja un pegado, como en Excel. Medido en excel_copying.json."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import Enum
from itertools import groupby

from domain.formulas.translate import Turn, copy_formula, turn_formula
from domain.sheets.cells import Cell, Formula, FormulaKind, Sheet
from domain.sheets.editing import EditError, blocks_of, group_firsts, own_formula
from domain.sheets.formatting import grown_over_merged
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

# Con más, la ventana dejaría de responder mientras se pega.
MAX_PASTED = 100_000
TOO_MANY = "Son demasiadas celdas: se pegan hasta 100 000."

Spot = tuple[int, int]


class Extra(Enum):
    """Lo que una celda lleva encima y va con ella al pegarla."""

    RULES = "rules"
    VALIDATIONS = "validations"
    LINKS = "links"
    NOTES = "notes"


class PasteKind(Enum):
    ALL = "all"
    VALUES = "values"
    FORMULAS = "formulas"
    FORMATS = "formats"

    @property
    def has_formats(self) -> bool:
        return self in (PasteKind.ALL, PasteKind.FORMATS)

    @property
    def extras(self) -> frozenset[Extra]:
        if self is PasteKind.ALL:
            return frozenset(Extra)
        return frozenset((Extra.RULES,)) if self is PasteKind.FORMATS else frozenset()


@dataclass(frozen=True, slots=True)
class Landing:
    """Un trozo seguido de lo copiado y la celda donde queda la primera. turns es traspuesto."""

    source: Area
    row: int
    column: int
    turns: bool = False

    @property
    def target(self) -> Area:
        return self.moved(self.source)

    def moved(self, area: Area) -> Area | None:
        """Dónde queda la parte copiada de un rango; None si no se copió nada de él."""
        found = area.meeting(self.source)
        if found is None:
            return None
        top, bottom = found.top - self.source.top, found.bottom - self.source.top
        left, right = found.left - self.source.left, found.right - self.source.left
        if self.turns:
            top, left, bottom, right = left, top, right, bottom
        return Area(self.row + top, self.column + left, self.row + bottom, self.column + right)


@dataclass(frozen=True, slots=True)
class Copied:
    """Lo que se copia. Con un filtro puesto (is_filtered), solo las filas que se ven."""

    sheet: Sheet
    area: Area
    is_filtered: bool = False


@dataclass(slots=True)
class PastePlan:
    """
    area es lo que queda elegido. cells trae cada celda que se escribe, con su estilo; None la
    quita. merged son todas las combinadas de la hoja. landings es a dónde va cada trozo copiado,
    para lo que las celdas llevan encima.
    """

    area: Area
    merged: list[Area]
    cells: dict[Spot, Cell | None] = field(default_factory=dict)
    landings: list[Landing] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _Block:
    """Lo copiado sin las filas que no se copian. Al trasponer, sus filas van como columnas."""

    rows: list[int] | range
    columns: range
    turns: bool

    @property
    def height(self) -> int:
        return len(self.columns if self.turns else self.rows)

    @property
    def width(self) -> int:
        return len(self.rows if self.turns else self.columns)

    def spot(self, down: int, right: int) -> Spot:
        """La celda copiada que va a esa posición de lo pegado, contando desde 0."""
        if self.turns:
            return self.rows[right], self.columns[down]
        return self.rows[down], self.columns[right]

    def landings(self, top: int, left: int) -> Iterator[Landing]:
        """Lo copiado por tramos de filas seguidas, pegado desde esa celda."""
        places = enumerate(self.rows)
        if isinstance(self.rows, range):
            runs = [(0, self.rows[0], self.rows[-1])]
        else:
            groups = (list(run) for _, run in groupby(places, key=lambda pair: pair[1] - pair[0]))
            runs = [(run[0][0], run[0][1], run[-1][1]) for run in groups]
        for step, first, last in runs:
            source = Area(first, self.columns[0], last, self.columns[-1])
            row, column = (top, left + step) if self.turns else (top + step, left)
            yield Landing(source, row, column, self.turns)


def planned_paste(
    copied: Copied,
    sheet: Sheet,
    target: Area,
    kind: PasteKind = PasteKind.ALL,
    *,
    turns: bool = False,
    is_filtered: bool = False,
) -> PastePlan:
    """
    Lo que deja pegar lo copiado en el área elegida de sheet. is_filtered es que esa hoja tiene
    un filtro puesto. EditError si Excel no lo deja o la suite todavía no puede.
    """
    area = copied.area
    rows = range(area.top, area.bottom + 1)
    if copied.is_filtered:
        rows = [row for row in rows if not copied.sheet.is_row_hidden(row)]
        if not rows:
            raise EditError("Lo copiado está oculto por el filtro.")
    block = _Block(rows, range(area.left, area.right + 1), turns)
    target = grown_over_merged(sheet, target)
    if (block.height, block.width) == (1, 1) and target in sheet.merged:
        return _into_merged(copied, sheet, target, kind, block.spot(0, 0))
    corners, chosen = _corners(block, sheet, target, is_filtered)
    tiles = [
        Area(top, left, top + block.height - 1, left + block.width - 1) for top, left in corners
    ]
    has_many = (block.height, block.width) != (1, 1) and len(tiles) > 1
    if has_many and copied.sheet is sheet and chosen.overlaps(area):
        raise EditError("Lo copiado no se puede repetir sobre sí mismo: pégalo en otro sitio.")
    contents = _contents(copied, block, kind)
    if len(tiles) * max(len(contents), 1) > MAX_PASTED:
        raise EditError(f"Son demasiadas celdas: se pegan hasta {MAX_PASTED:,}.".replace(",", " "))
    plan = PastePlan(chosen, _merged(copied, block, sheet, tiles, kind))
    plan.landings = [landing for corner in corners for landing in block.landings(*corner)]
    _check_blocks(sheet, tiles)
    skipped = _cut_by_lines(copied, block) if kind.has_formats else []
    for tile in tiles:
        for row, column, _ in _with_bands(sheet, tile, kind):
            spot = row - tile.top, column - tile.left
            here = Area(*spot, *spot)
            if spot not in contents and not any(area.overlaps(here) for area in skipped):
                plan.cells[row, column] = _pasted(None, 0, sheet, (row, column), kind)
        for (down, right), (source, cell) in contents.items():
            here = Area(down, right, down, right)
            if any(area.overlaps(here) for area in skipped):
                continue
            spot = tile.top + down, tile.left + right
            moved = _moved(cell, source, spot, area, turns)
            plan.cells[spot] = _pasted(moved, copied.sheet.style_at(*source), sheet, spot, kind)
    return plan


def _corners(
    block: _Block, sheet: Sheet, target: Area, is_filtered: bool
) -> tuple[list[Spot], Area]:
    """
    Dónde empieza cada repetición de lo copiado, y qué queda elegido. Lo elegido se llena si es
    múltiplo de lo copiado; si no, se pega una vez.
    """
    high, wide = target.bottom - target.top + 1, target.right - target.left + 1
    # Una sola fila o columna elegida se extiende hasta lo que mide lo copiado.
    high, wide = max(high, block.height * (high == 1)), max(wide, block.width * (wide == 1))
    if high % block.height or wide % block.width:
        high, wide = block.height, block.width
    chosen = Area(target.top, target.left, target.top + high - 1, target.left + wide - 1)
    if chosen.bottom > MAX_ROW or chosen.right > MAX_COLUMN:
        raise EditError("Lo copiado no cabe en la hoja desde esa celda.")
    if (high // block.height) * (wide // block.width) > MAX_PASTED:
        raise EditError(f"Son demasiadas celdas: se pegan hasta {MAX_PASTED:,}.".replace(",", " "))
    tops, row = [], chosen.top
    while row <= chosen.bottom:
        # Con filtro, cada repetición después de la primera empieza en una fila que se ve,
        # aunque la última se salga de lo elegido.
        if is_filtered and tops and sheet.is_row_hidden(row):
            row += 1
            continue
        tops.append(row)
        row += block.height
    lefts = range(chosen.left, chosen.right + 1, block.width)
    return [(top, left) for top in tops for left in lefts], chosen


def _contents(copied: Copied, block: _Block, kind: PasteKind) -> dict[Spot, tuple[Spot, Cell]]:
    """
    Las celdas copiadas por su posición en lo pegado, desde 0, con su propia fórmula y de dónde
    salen. Las que no están guardadas van si su fila o su columna les da un estilo.
    """
    sheet, area = copied.sheet, copied.area
    places = {row: number for number, row in enumerate(block.rows)}
    # Con saltos entre las filas copiadas, Excel pega los resultados.
    has_gaps = len(places) != block.rows[-1] - block.rows[0] + 1
    keeps_formulas = kind is PasteKind.FORMULAS or (kind is PasteKind.ALL and not has_gaps)
    firsts = group_firsts(sheet) if keeps_formulas else {}
    found = {}
    for row, column, cell in _with_bands(sheet, area, kind):
        if row not in places:
            continue
        formula = own_formula(sheet, row, column, firsts) if keeps_formulas else None
        if formula is not None and formula.kind is not FormulaKind.NORMAL:
            raise EditError(
                "Todavía no se puede copiar una fórmula matricial; sí pegar solo sus valores."
            )
        runs = cell.runs if kind is PasteKind.ALL else ()
        down, right = places[row], column - area.left
        spot = (right, down) if block.turns else (down, right)
        value = None if formula else cell.value
        found[spot] = (row, column), Cell(value, formula, cell.style, runs)
        if len(found) > MAX_PASTED:
            raise EditError(TOO_MANY)
    return found


def _with_bands(sheet: Sheet, area: Area, kind: PasteKind) -> Iterator[tuple[int, int, Cell]]:
    yield from sheet.cells_in(area)
    if _has_whole_lines(area) or not kind.has_formats:
        return
    styled_rows = {row for row, item in sheet.row_formats.items() if item.style}
    bands = [
        range(max(first, area.left), min(last, area.right) + 1)
        for first, last, _ in sheet.column_styles()
    ]
    columns = {column for band in bands for column in band}
    for row in range(area.top, area.bottom + 1) if columns or styled_rows else ():
        everything = range(area.left, area.right + 1)
        for column in everything if row in styled_rows else sorted(columns):
            if sheet.cell(row, column) is None:
                yield row, column, Cell(style=sheet.style_at(row, column))


def _moved(cell: Cell, source: Spot, spot: Spot, area: Area, turns: bool) -> Cell:
    """La celda con su fórmula corrida, o girada, hasta su sitio."""
    if cell.formula is None:
        return cell
    text = cell.formula.text
    if turns:
        down, right = source[0] - area.top, source[1] - area.left
        text = turn_formula(text, Turn(area, spot[0] - right, spot[1] - down))
    else:
        text = copy_formula(text, spot[0] - source[0], spot[1] - source[1])
    return replace(cell, formula=Formula(text))


def _pasted(
    cell: Cell | None, style: int, sheet: Sheet, spot: Spot, kind: PasteKind
) -> Cell | None:
    """Cómo queda la celda de spot. cell y style son lo copiado; None es que estaba vacía."""
    old = sheet.cell(*spot) or Cell(style=sheet.style_at(*spot))
    if kind is PasteKind.FORMATS:
        new = replace(old, formula=own_formula(sheet, *spot), style=style)
    else:
        kept = style if kind is PasteKind.ALL else old.style
        new = replace(cell or Cell(), style=kept)
    is_plain = new == Cell(style=sheet.band_style(*spot))
    return None if is_plain else new


def _into_merged(
    copied: Copied, sheet: Sheet, target: Area, kind: PasteKind, source: Spot
) -> PastePlan:
    """Una sola celda sobre una combinada: le llega el contenido, y ella guarda su aspecto."""
    spot, merged = (target.top, target.left), list(sheet.merged)
    block = _Block([source[0]], range(source[1], source[1] + 1), False)
    if kind is PasteKind.VALUES:
        raise EditError("Para pegar valores, las combinadas deben tener el mismo tamaño.")
    _, cell = _contents(copied, block, kind).get((0, 0), (source, Cell()))
    if kind is PasteKind.FORMATS:
        merged.remove(target)
        style = copied.sheet.style_at(*source)
        spots = [
            (row, column)
            for row in range(target.top, target.bottom + 1)
            for column in range(target.left, target.right + 1)
        ]
        cells = {place: _pasted(None, style, sheet, place, kind) for place in spots}
        landings = [landing for place in spots for landing in block.landings(*place)]
        return PastePlan(target, merged, cells, landings)
    moved = _moved(cell, source, spot, copied.area, False)
    return PastePlan(target, merged, {spot: replace(moved, style=sheet.style_at(*spot))})


def _merged(
    copied: Copied, block: _Block, sheet: Sheet, tiles: list[Area], kind: PasteKind
) -> list[Area]:
    """Las combinadas de la hoja tras pegar. EditError si alguna queda a medias."""
    inner = [
        found
        for area in copied.sheet.merged_in(copied.area)
        if not (_has_whole_lines(copied.area) and not copied.area.contains(area))
        and (found := _in_block(area, copied, block))
        and (found.top, found.left) != (found.bottom, found.right)
    ]
    new = [
        Area(tile.top + a.top, tile.left + a.left, tile.top + a.bottom, tile.left + a.right)
        for tile in tiles
        for a in inner
    ]
    touched = {area for tile in tiles for area in sheet.merged_in(tile)}
    if not kind.has_formats:
        if touched - set(new):
            raise EditError("Para pegar ahí, las combinadas deben tener el mismo tamaño.")
        return list(sheet.merged)
    whole = _around(tiles)
    if any(not whole.contains(area) for area in touched):
        raise EditError("No se puede pegar sobre una parte de una celda combinada.")
    return [area for area in sheet.merged if area not in touched] + new


def _in_block(area: Area, copied: Copied, block: _Block) -> Area | None:
    """La parte copiada de una combinada, por su posición en lo pegado, desde 0."""
    lines = [i for i, row in enumerate(block.rows) if area.top <= row <= area.bottom]
    if not lines:
        return None
    left = max(area.left, copied.area.left) - copied.area.left
    right = min(area.right, copied.area.right) - copied.area.left
    if block.turns:
        return Area(left, lines[0], right, lines[-1])
    return Area(lines[0], left, lines[-1], right)


def _cut_by_lines(copied: Copied, block: _Block) -> list[Area]:
    """
    Lo que Excel no pega al copiar filas o columnas enteras: las combinadas que cortan. Los
    valores sí los pega.
    """
    if not _has_whole_lines(copied.area):
        return []
    cut = [a for a in copied.sheet.merged_in(copied.area) if not copied.area.contains(a)]
    return [found for area in cut if (found := _in_block(area, copied, block))]


def _has_whole_lines(area: Area) -> bool:
    return area.bottom - area.top + 1 == MAX_ROW or area.right - area.left + 1 == MAX_COLUMN


def _check_blocks(sheet: Sheet, tiles: list[Area]) -> None:
    whole = _around(tiles)
    for area in blocks_of(sheet):
        if any(area.overlaps(tile) for tile in tiles) and not whole.contains(area):
            raise EditError(f"No se puede cambiar parte de la matriz {area}.")


def _around(tiles: list[Area]) -> Area:
    return Area(tiles[0].top, tiles[0].left, tiles[-1].bottom, tiles[-1].right)
