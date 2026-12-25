"""Buscar y reemplazar en el escritorio."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from app.desk import WorkbookDesk
from app.desk_views import Edited, Spot
from app.finding import Replaced
from app.workbooks import OpenWorkbook
from domain.sheets.finding import Search
from domain.sheets.history import Change, Snapshot
from domain.sheets.references import Area


@dataclass(frozen=True, slots=True)
class FoundView:
    """La celda a la que se va, y cuál es de las count que hay, desde 1. spot es None sin ninguna."""

    count: int
    position: int = 0
    spot: Spot | None = None


@dataclass(frozen=True, slots=True)
class ReplacedView:
    """
    En cuántas celdas se reemplazó. stopped_at es la fórmula que habría quedado mal escrita, donde
    se detuvo, y arrays, cuántas celdas no se tocaron por ser de una matriz.
    """

    edited: Edited
    count: int
    stopped_at: Spot | None
    arrays: int


class FindingDesk:
    """Busca en el libro que tiene abierto el escritorio. Con area, solo dentro de ella."""

    def __init__(self, desk: WorkbookDesk) -> None:
        self._desk = desk

    def find(
        self,
        index: int,
        search: Search,
        after: tuple[int, int],
        *,
        backwards: bool = False,
        in_values: bool = False,
        area: Area | None = None,
    ) -> FoundView:
        """La siguiente después de una celda, por filas; tras la última vuelve a la primera."""
        spots = self._desk.read(
            index, lambda book: _inside(book.find_cells(index, search, in_values=in_values), area)
        )
        if not spots:
            return FoundView(0)
        place = bisect_left(spots, after) - 1 if backwards else bisect_right(spots, after)
        place %= len(spots)
        return FoundView(len(spots), place + 1, Spot(*spots[place]))

    def replace(
        self, index: int, search: Search, new: str, area: Area | None = None
    ) -> ReplacedView:
        """Reemplaza en todas las celdas o, con area, en las suyas: un solo cambio."""
        made: list[Replaced] = []

        def order(book: OpenWorkbook) -> Change:
            spots = area and set(_inside(book.find_cells(index, search), area))
            made.append(book.replace_cells(index, search, new, spots))
            return made[0].change or Change(index, Snapshot({}), Snapshot({}))

        edited = self._desk.change(index, order)
        done = made[0]
        stopped_at = done.stopped_at and Spot(*done.stopped_at)
        return ReplacedView(edited, done.count, stopped_at, len(done.arrays))


def _inside(spots: list[tuple[int, int]], area: Area | None) -> list[tuple[int, int]]:
    if area is None:
        return spots
    return [spot for spot in spots if area.contains(Area(*spot, *spot))]
