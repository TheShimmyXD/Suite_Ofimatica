"""
Qué pasa con las posiciones de una hoja cuando entran o salen filas o columnas.

Todo está medido en Excel (tests/fixtures/excel_structure.json).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area


@dataclass(frozen=True, slots=True)
class Shift:
    """count filas (o columnas) nuevas antes de first, o que se borran desde first."""

    first: int
    count: int
    deletes: bool = False
    by_columns: bool = False
    # Los datos de una tabla cuando la fila nueva va antes de la primera o justo antes de los
    # totales: la tabla crece, y con ella los rangos que abarcan todos sus datos.
    body: Area | None = None

    @property
    def size(self) -> int:
        """Cuántas filas o columnas tiene la hoja."""
        return MAX_COLUMN if self.by_columns else MAX_ROW

    @property
    def last(self) -> int:
        """La última que entra o que sale."""
        return self.first + self.count - 1

    def line(self, number: int) -> int | None:
        """Dónde queda una fila o columna; None si se borra o si se sale de la hoja."""
        if number < self.first:
            return number
        if not self.deletes:
            moved = number + self.count
            return moved if moved <= self.size else None
        return None if number <= self.last else number - self.count

    def span(self, first: int, last: int) -> tuple[int, int] | None:
        """
        Dónde queda un tramo: crece si algo entra en medio y se acorta si pierde una parte. None
        si no queda nada. El que llega al final de la hoja sigue llegando.
        """
        if last == self.size and first < last:
            if first == 1:
                return first, last
            start = min(first, self.first) if self.deletes and first <= self.last else None
            start = start or self.line(first)
            return None if start is None else (start, last)
        if self.deletes:
            start = self.first if self.first <= first <= self.last else self.line(first)
            end = self.first - 1 if self.first <= last <= self.last else self.line(last)
            return (start, end) if start <= end else None
        start = self.line(first)
        return None if start is None else (start, self.line(last) or self.size)

    def area(self, area: Area) -> Area | None:
        """Dónde queda un rango; None si no queda nada."""
        found = self.span(*self.lines(area))
        return found and self._with_lines(area, *found)

    def formatted_area(self, area: Area) -> Area | None:
        """
        Igual, para lo que va con el formato (reglas y validaciones): lo nuevo toma el de la fila
        de arriba o la columna de la izquierda, así que un rango que acaba ahí también crece.
        """
        first, last = self.lines(area)
        if not self.deletes and last == self.first - 1:
            return self._with_lines(area, first, min(last + self.count, self.size))
        return self.area(area)

    def grown_body(self, area: Area) -> Area | None:
        """El rango con la fila nueva, si abarca todos los datos de la tabla que crece."""
        body = self.body
        if body is None or (area.top, area.bottom) != (body.top, body.bottom):
            return None
        if area.left < body.left or area.right > body.right:
            return None
        return replace(area, bottom=area.bottom + self.count)

    def place(self, row: int, column: int) -> tuple[int, int] | None:
        """Dónde queda una celda; None si se borra."""
        moved = self.line(column if self.by_columns else row)
        if moved is None:
            return None
        return (row, moved) if self.by_columns else (moved, column)

    def cuts(self, area: Area) -> bool:
        """Si parte un bloque que Excel no deja partir: le entra algo en medio o pierde un trozo."""
        first, last = self.lines(area)
        if not self.deletes:
            return first < self.first <= last
        touches = self.first <= last and first <= self.last
        return touches and not (self.first <= first and last <= self.last)

    def lines(self, area: Area) -> tuple[int, int]:
        """Primera y última fila del rango, o columna."""
        return (area.left, area.right) if self.by_columns else (area.top, area.bottom)

    def _with_lines(self, area: Area, first: int, last: int) -> Area:
        if self.by_columns:
            return replace(area, left=first, right=last)
        return replace(area, top=first, bottom=last)
