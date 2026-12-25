"""Qué se puede deshacer y rehacer."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from domain.sheets.cells import Cell
from domain.sheets.lines import LineState
from domain.sheets.references import Area

# Cuántos cambios se recuerdan.
MAX_CHANGES = 1000

# Por posición; None es que la hoja no guardaba la celda.
Cells = dict[tuple[int, int], Cell | None]
# Por fila, su alto en puntos; None es el de la hoja.
Heights = Mapping[int, float | None]


@dataclass(frozen=True, slots=True)
class SheetExtras:
    """
    Lo que una hoja lleva después de sus celdas (reglas, validaciones, enlaces) y sus relaciones,
    como están en el archivo. relations es None si no tiene. parts son las otras partes que el
    cambio tocó, como las de sus notas; None es que no estaba. types es la lista de tipos del
    archivo, si cambió. head son las propiedades de la hoja, que van antes de las celdas: vacío si
    no tiene, y None si el cambio no las toca.
    """

    tail: bytes
    relations: bytes | None
    parts: Mapping[str, bytes | None] = field(default_factory=dict)
    types: bytes | None = None
    head: bytes | None = None


@dataclass(frozen=True, slots=True)
class Snapshot:
    """
    Cómo estaban unas celdas, y las filas que cambiaron de alto con ellas. merged son todas las
    combinadas de la hoja, extras lo que va encima, y lines las filas y columnas enteras; None si
    el cambio no los toca.
    """

    cells: Cells
    heights: Heights = field(default_factory=dict)
    merged: tuple[Area, ...] | None = None
    extras: SheetExtras | None = None
    lines: LineState | None = None


@dataclass(frozen=True, slots=True)
class Change:
    """
    Un cambio hecho de una vez en una hoja, con lo que había antes y lo que quedó. area es la
    que se muestra, si no es la de sus celdas. by_filter es que sus filas las esconde un filtro.
    """

    sheet: int
    before: Snapshot
    after: Snapshot
    area: Area | None = None
    by_filter: bool = False

    @property
    def is_empty(self) -> bool:
        before, after = self.before, self.after
        if before.cells or before.heights:
            return False
        return (before.merged, before.extras, before.lines) == (
            after.merged,
            after.extras,
            after.lines,
        )

    @property
    def resizes(self) -> bool:
        """Si cambia dónde va cada celda, o cómo se ve donde no hay: altos, combinadas, columnas."""
        before, after = self.before, self.after
        return bool(after.heights) or (before.merged, before.lines) != (after.merged, after.lines)


@dataclass(slots=True)
class History[Item]:
    done: list[Item] = field(default_factory=list)
    undone: list[Item] = field(default_factory=list)

    def add(self, change: Item) -> None:
        """Un cambio nuevo olvida lo que se había deshecho."""
        self.done.append(change)
        del self.done[:-MAX_CHANGES]
        self.undone.clear()
