"""Qué se puede deshacer y rehacer."""

from __future__ import annotations

from dataclasses import dataclass, field

from domain.sheets.cells import Cell

# Cuántos cambios se recuerdan.
MAX_CHANGES = 1000

# Por posición; None es que la hoja no guardaba la celda.
Cells = dict[tuple[int, int], Cell | None]


@dataclass(frozen=True, slots=True)
class Change:
    """Un cambio hecho de una vez, con las celdas de una hoja antes y después."""

    sheet: int
    before: Cells
    after: Cells


@dataclass(slots=True)
class History:
    done: list[Change] = field(default_factory=list)
    undone: list[Change] = field(default_factory=list)

    def add(self, change: Change) -> None:
        """Un cambio nuevo olvida lo que se había deshecho."""
        self.done.append(change)
        del self.done[:-MAX_CHANGES]
        self.undone.clear()
