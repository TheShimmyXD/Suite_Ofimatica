"""Qué suma la autosuma (Alt+=) y dónde lo escribe, como lo hace Excel."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum
from functools import cached_property

from domain.formulas.areas import areas_in
from domain.sheets.cells import Cell, Formula, FormulaKind, Sheet
from domain.sheets.editing import own_formula
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area

# Al llenar una fila o columna vacía. Con una columna entera, el libro crecería sin necesidad.
MAX_FILLED = 100_000

_RX_SUM = re.compile(r"\s*(?:SUM|SUBTOTAL)\([^()]*\)\s*", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Total:
    """
    Una suma en su celda. areas va de lo más cercano a lo más lejano, vacía si no hay qué sumar;
    filtered es que suma filas de un filtro, y las que no se ven no cuentan.
    """

    row: int
    column: int
    areas: tuple[Area, ...] = ()
    filtered: bool = False

    @property
    def text(self) -> str:
        """La fórmula, como va en el archivo."""
        opening = "SUBTOTAL(9," if self.filtered else "SUM("
        return f"{opening}{','.join(map(str, self.areas))})"


@dataclass(frozen=True, slots=True)
class AutoSum:
    """
    selection es lo que queda elegido. Con is_draft la única suma queda abierta en su celda para
    corregirla; si no, se escriben todas.
    """

    selection: Area
    totals: tuple[Total, ...]
    is_draft: bool = False


class _Way(Enum):
    """Hacia dónde se buscan los números."""

    UP = "up"
    LEFT = "left"


class _Kind(Enum):
    """
    Una suma de su propia fila, al buscar hacia arriba, es un número más (ACROSS); las otras son
    subtotales. Al buscar hacia la izquierda, igual con su columna.
    """

    BLANK = "blank"
    NUMBER = "number"
    ACROSS = "across"
    SUBTOTAL = "subtotal"
    OTHER = "other"


_ADDED = (_Kind.NUMBER, _Kind.ACROSS, _Kind.SUBTOTAL)


def auto_sum(
    sheet: Sheet, area: Area, active: tuple[int, int], filters: Sequence[Area] = ()
) -> AutoSum:
    """area es lo elegido y active su celda activa. filters son los rangos con filas filtradas."""
    return _Proposal(sheet, filters).of(area, active)


class _Proposal:
    def __init__(self, sheet: Sheet, filters: Sequence[Area]) -> None:
        self._sheet = sheet
        self._filters = filters

    def of(self, area: Area, active: tuple[int, int]) -> AutoSum:
        if _is_single(area) or area in self._sheet.merged:
            return self._draft(active)
        area = self._without_titles(area)
        if not self._has_numbers(area):
            return self._of_empty(area, active)
        is_row = area.top == area.bottom
        at_bottom = not is_row and self._ends_in_totals(area, _Way.UP)
        at_right = area.left < area.right and self._ends_in_totals(area, _Way.LEFT)
        data = replace(area, bottom=area.bottom - at_bottom, right=area.right - at_right)
        if at_bottom or at_right:
            totals = self._below(data, area.bottom) if at_bottom else []
            totals += self._beside(data, area.right) if at_right else []
            if at_bottom and at_right:
                corner = Area(area.bottom, data.left, area.bottom, data.right)
                totals.append(Total(area.bottom, area.right, (corner,)))
            return AutoSum(area, tuple(totals))
        # Excel deja elegida la línea siguiente aunque esté ocupada y la suma vaya más allá.
        if is_row:
            line = self._next_free(area, _Way.LEFT)
            totals = self._beside(data, line) if line else []
            grown = replace(area, right=min(area.right + 1, MAX_COLUMN))
        else:
            line = self._next_free(area, _Way.UP)
            totals = self._below(data, line) if line else []
            grown = replace(area, bottom=min(area.bottom + 1, MAX_ROW))
        return AutoSum(grown, tuple(totals)) if totals else self._draft(active)

    def _of_empty(self, area: Area, active: tuple[int, int]) -> AutoSum:
        """Sin números: una fila o columna vacía se llena con lo que se propone en la primera."""
        first = self._near(area.top, area.left)
        size = (area.bottom - area.top + 1) * (area.right - area.left + 1)
        is_line = area.top == area.bottom or area.left == area.right
        can_fill = is_line and 1 < size <= MAX_FILLED and self._is_blank(area)
        if not can_fill or not first.areas:
            inside = area.overlaps(Area(*active, *active))
            return self._draft(active if inside else (area.top, area.left))
        totals = (
            Total(row, column, _moved(first, row, column), first.filtered)
            for row in range(area.top, area.bottom + 1)
            for column in range(area.left, area.right + 1)
        )
        return AutoSum(area, tuple(totals))

    def _draft(self, spot: tuple[int, int]) -> AutoSum:
        return AutoSum(Area(*spot, *spot), (self._near(*spot),), is_draft=True)

    def _near(self, row: int, column: int) -> Total:
        """
        Lo que se propone en una celda: lo de arriba. Lo de su fila, si arriba no hay nada, o si
        hay subtotales y en la fila números.
        """
        above, kind = self._found(row, column, _Way.UP)
        if kind in (None, _Kind.SUBTOTAL):
            beside, other = self._found(row, column, _Way.LEFT)
            if beside and (kind is None or other is _Kind.NUMBER):
                return Total(row, column, beside)
        return Total(row, column, above, self._is_filtered(above))

    def _found(
        self, row: int, column: int, way: _Way, first: int | None = None
    ) -> tuple[tuple[Area, ...], _Kind | None]:
        """
        Las celdas que se suman desde esa, y de qué clase son. Con first no se pasa
        de esa línea, y entre los subtotales puede haber vacías o textos.
        """

        def kind(line: int) -> _Kind:
            spot = (line, column) if way is _Way.UP else (row, line)
            return self._kind(*spot, way) if line >= (first or 1) else _Kind.BLANK

        lines = self._filled(row, column, way)
        near = next((line for line in lines if kind(line) in _ADDED), None)
        if near is None:
            return (), None
        if kind(near) is _Kind.SUBTOTAL:
            found = [near]
            for line in lines[lines.index(near) + 1 :]:
                is_next = line == near - 1 and kind(line) in _ADDED
                if first is None and not is_next:
                    break
                near = line
                if kind(line) is _Kind.SUBTOTAL and self._adds_its_line(row, column, line, way):
                    found.append(line)
            return tuple(_span(row, column, way, line, line) for line in found), _Kind.SUBTOTAL
        # Un número no se junta con ninguna suma; una suma de su fila, con números y otras iguales.
        joined = (_Kind.NUMBER,) if kind(near) is _Kind.NUMBER else (_Kind.NUMBER, _Kind.ACROSS)
        start = near
        while kind(start - 1) in joined:
            start -= 1
        # Llega hasta la celda de al lado, aunque entre medias haya vacías o textos.
        last = (row if way is _Way.UP else column) - 1
        # Una sola suma de su fila pesa como un subtotal; varias seguidas, como números.
        is_alone = start == near and kind(near) is _Kind.ACROSS
        return (_span(row, column, way, start, last),), _Kind.SUBTOTAL if is_alone else kind(near)

    def _adds_its_line(self, row: int, column: int, line: int, way: _Way) -> bool:
        """Si el subtotal de esa línea suma celdas de su columna, o de su fila."""
        if way is _Way.UP:
            areas = self._added(line, column)
            return all(area.left == area.right == column for area in areas)
        areas = self._added(row, line)
        return all(area.top == area.bottom == row for area in areas)

    def _filled(self, row: int, column: int, way: _Way) -> list[int]:
        """Las líneas con celda antes de esa, de la más cercana a la más lejana."""
        if way is _Way.LEFT:
            found = (c for c in self._sheet.rows.get(row, {}) if c < column)
        else:
            found = (r for r, cells in self._sheet.rows.items() if r < row and column in cells)
        return sorted(found, reverse=True)

    def _below(self, data: Area, row: int) -> list[Total]:
        """La suma de cada columna con algo, en esa fila."""
        totals = []
        for column in sorted(
            {c for _, c, cell in self._sheet.cells_in(data) if _has_content(cell)}
        ):
            areas = self._whole(replace(data, left=column, right=column), _Way.UP)
            totals.append(Total(row, column, areas, self._is_filtered(areas)))
        return totals

    def _beside(self, data: Area, column: int) -> list[Total]:
        """La suma de cada fila con algo, en esa columna."""
        rows = sorted({r for r, _, cell in self._sheet.cells_in(data) if _has_content(cell)})
        return [
            Total(row, column, self._whole(replace(data, top=row, bottom=row), _Way.LEFT))
            for row in rows
        ]

    def _whole(self, line: Area, way: _Way) -> tuple[Area, ...]:
        """La línea entera o, si tiene subtotales, lo que se propondría justo después de ella."""
        if way is _Way.UP:
            kinds = (self._kind(r, c, way) for r, c, _ in self._sheet.cells_in(line))
            if _Kind.SUBTOTAL in kinds:
                return self._found(line.bottom + 1, line.left, way, line.top)[0]
        elif self._has_subtotals_of(line, way):
            return self._found(line.top, line.right + 1, way, line.left)[0]
        return (line,)

    def _has_subtotals_of(self, line: Area, way: _Way) -> bool:
        """Si en la línea hay subtotales que solo suman celdas de ella."""
        return any(
            self._kind(row, column, way) is _Kind.SUBTOTAL
            and all(_is_inside(area, line) for area in self._added(row, column))
            for row, column, _ in self._sheet.cells_in(line)
        )

    def _ends_in_totals(self, area: Area, way: _Way) -> bool:
        """
        Si las sumas van en la última línea del área. En una sola columna o fila con subtotales
        de lo elegido, la suma que haya al final es otro subtotal: el total va después.
        """
        last = area.bottom if way is _Way.UP else area.right
        if not self._can_hold(area, last, way):
            return False
        if way is _Way.UP:
            is_line, end = area.left == area.right, replace(area, top=last)
            data = replace(area, bottom=last - 1)
        else:
            is_line, end = area.top == area.bottom, replace(area, left=last)
            data = replace(area, right=last - 1)
        return not is_line or self._is_blank(end) or not self._has_subtotals_of(data, way)

    def _next_free(self, area: Area, way: _Way) -> int | None:
        """La primera línea después del área donde cabe la suma; None si no hay."""
        if way is _Way.UP:
            for row in range(area.bottom + 1, MAX_ROW + 1):
                if self._can_hold(area, row, way):
                    return row
            return None
        for column in range(area.right + 1, MAX_COLUMN + 1):
            if self._can_hold(area, column, way):
                return column
        return None

    def _can_hold(self, area: Area, number: int, way: _Way) -> bool:
        """Si las sumas del área caben en esa línea: solo tiene vacías y sumas, que se rehacen."""
        if way is _Way.UP:
            line = replace(area, top=number, bottom=number)
            corner = (number, area.right)
        else:
            line = replace(area, left=number, right=number)
            corner = (area.bottom, number)
        is_line = area.top == area.bottom or area.left == area.right
        held = (_Kind.BLANK, _Kind.SUBTOTAL)
        return all(
            self._kind(row, column, way) in held
            # La esquina de una tabla puede sumar hacia cualquiera de los dos lados.
            or (not is_line and (row, column) == corner and self._added(row, column))
            for row, column, _ in self._sheet.cells_in(line)
        )

    def _without_titles(self, area: Area) -> Area:
        """Sin las primeras filas y columnas que no tienen números: textos, o vacías en una tabla."""
        if self._is_blank(area):
            return area
        while area.top < area.bottom and self._is_title(area, replace(area, bottom=area.top)):
            area = replace(area, top=area.top + 1)
        while area.left < area.right and self._is_title(area, replace(area, right=area.left)):
            area = replace(area, left=area.left + 1)
        return area

    def _is_title(self, area: Area, line: Area) -> bool:
        if self._has_numbers(line):
            return False
        is_table = area.top < area.bottom and area.left < area.right
        values = (cell.value for _, _, cell in self._sheet.cells_in(line))
        return is_table or any(isinstance(value, str) for value in values)

    def _is_blank(self, area: Area) -> bool:
        return not any(_has_content(cell) for _, _, cell in self._sheet.cells_in(area))

    def _has_numbers(self, area: Area) -> bool:
        return any(
            self._kind(row, column, _Way.UP) in _ADDED
            for row, column, _ in self._sheet.cells_in(area)
        )

    def _is_filtered(self, areas: Sequence[Area]) -> bool:
        return any(area.overlaps(other) for area in areas for other in self._filters)

    def _kind(self, row: int, column: int, way: _Way) -> _Kind:
        cell = self._sheet.cell(row, column)
        if cell is None or not _has_content(cell):
            return _Kind.BLANK
        if areas := self._added(row, column):
            if way is _Way.UP:
                is_across = all(area.top == area.bottom == row for area in areas)
            else:
                is_across = all(area.left == area.right == column for area in areas)
            return _Kind.ACROSS if is_across else _Kind.SUBTOTAL
        is_number = isinstance(cell.value, int | float) and not isinstance(cell.value, bool)
        return _Kind.NUMBER if is_number else _Kind.OTHER

    def _added(self, row: int, column: int) -> list[Area]:
        """Lo que suma una celda que es solo una suma de su hoja; si no lo es, nada."""
        formula = own_formula(self._sheet, row, column) if self._may_add(row, column) else None
        if formula is None or not _RX_SUM.fullmatch(formula.text):
            return []
        found = list(areas_in(formula.text))
        return [area for _, area in found] if all(sheet is None for sheet, _ in found) else []

    def _may_add(self, row: int, column: int) -> bool:
        """Descarta rápido lo que no es una suma: buscar el texto de un grupo recorre la hoja."""
        cell = self._sheet.cell(row, column)
        if cell is None or cell.formula is None:
            return False
        if cell.formula.kind is FormulaKind.SHARED and not cell.formula.text:
            return cell.formula.group in self._sum_groups
        return _RX_SUM.fullmatch(cell.formula.text) is not None

    @cached_property
    def _sum_groups(self) -> set[int | None]:
        return {
            cell.formula.group
            for cells in self._sheet.rows.values()
            for cell in cells.values()
            if cell.formula is not None
            and cell.formula.kind is FormulaKind.SHARED
            and _RX_SUM.fullmatch(cell.formula.text)
        }


def adds_the_same(formula: Formula | None, total: Total) -> bool:
    """Si esa fórmula ya es la suma, aunque nombre las celdas de otra manera (A1:A1)."""
    if formula is None or not _RX_SUM.fullmatch(formula.text):
        return False
    is_same_kind = formula.text.upper().split("(")[0] == total.text.split("(")[0]
    return is_same_kind and [(None, area) for area in total.areas] == list(areas_in(formula.text))


def _is_single(area: Area) -> bool:
    return area.top == area.bottom and area.left == area.right


def _is_inside(area: Area, other: Area) -> bool:
    return (
        other.top <= area.top
        and area.bottom <= other.bottom
        and other.left <= area.left
        and area.right <= other.right
    )


def _has_content(cell: Cell) -> bool:
    return cell.value is not None or cell.formula is not None


def _span(row: int, column: int, way: _Way, first: int, last: int) -> Area:
    """De la línea first a la last, en la columna o la fila de esa celda."""
    if way is _Way.UP:
        return Area(first, column, last, column)
    return Area(row, first, row, last)


def _moved(total: Total, row: int, column: int) -> tuple[Area, ...]:
    """Lo que suma, como quedaría al copiarla a esa celda."""
    down, right = row - total.row, column - total.column
    return tuple(
        Area(area.top + down, area.left + right, area.bottom + down, area.right + right)
        for area in total.areas
    )
