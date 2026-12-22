"""Qué se puede deshacer y rehacer."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from domain.sheets.cells import Cell

# Cuántos cambios se recuerdan.
MAX_CHANGES = 1000

# Por posición; None es que la hoja no guardaba la celda.
Cells = dict[tuple[int, int], Cell | None]
# Por fila, su alto en puntos; None es el de la hoja.
Heights = Mapping[int, float | None]


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Cómo estaban unas celdas, y las filas que cambiaron de alto con ellas."""

    cells: Cells
    heights: Heights = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Change:
    """Un cambio hecho de una vez en una hoja, con lo que había antes y lo que quedó."""

    sheet: int
    before: Snapshot
    after: Snapshot

    @property
    def resizes(self) -> bool:
        return bool(self.after.heights)


@dataclass(slots=True)
class History:
    done: list[Change] = field(default_factory=list)
    undone: list[Change] = field(default_factory=list)

    def add(self, change: Change) -> None:
        """Un cambio nuevo olvida lo que se había deshecho."""
        self.done.append(change)
        del self.done[:-MAX_CHANGES]
        self.undone.clear()
