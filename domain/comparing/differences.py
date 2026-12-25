"""Las diferencias que hay entre dos versiones de un libro."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from domain.comparing.line_map import LineMap
from domain.sheets.references import Area


class ChangeKind(Enum):
    """Las clases de Spreadsheet Compare que la suite distingue, más filas y columnas."""

    LINES = "lines"
    VALUE = "value"
    FORMULA = "formula"
    # La fórmula es la misma y da otra cosa.
    RESULT = "result"
    FORMAT = "format"


class StylePart(Enum):
    """Qué parte del formato cambió."""

    NUMBER = "number"
    FONT = "font"
    FILL = "fill"
    BORDER = "border"
    ALIGNMENT = "alignment"
    PROTECTION = "protection"
    MERGED = "merged"


@dataclass(frozen=True, slots=True)
class Difference:
    """
    Un cambio, con su sitio en cada versión. En filas y columnas falta uno de los dos: old si son
    nuevas y new si se borraron. parts solo viene en los de formato.
    """

    kind: ChangeKind
    old: Area | None
    new: Area | None
    parts: tuple[StylePart, ...] = ()


@dataclass(frozen=True, slots=True)
class SheetPair:
    """Una hoja que está en las dos versiones: su posición en cada una y todo lo que cambió."""

    old: int
    new: int
    rows: LineMap
    columns: LineMap
    differences: tuple[Difference, ...] = ()


class SheetChangeKind(Enum):
    ADDED = "added"
    REMOVED = "removed"
    RENAMED = "renamed"
    MOVED = "moved"
    VISIBILITY = "visibility"


@dataclass(frozen=True, slots=True)
class SheetChange:
    """Un cambio de una hoja entera. old y new son su posición en cada versión."""

    kind: SheetChangeKind
    old: int | None
    new: int | None


@dataclass(frozen=True, slots=True)
class Comparison:
    """pairs va en el orden de la versión nueva."""

    sheet_changes: tuple[SheetChange, ...]
    pairs: tuple[SheetPair, ...]

    @property
    def count(self) -> int:
        return len(self.sheet_changes) + sum(len(pair.differences) for pair in self.pairs)
