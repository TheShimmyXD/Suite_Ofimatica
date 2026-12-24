"""Las reglas de validación de una hoja, como están en su archivo (ECMA-376, 18.3.1.32)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from domain.sheets.references import Area


class CheckKind(Enum):
    """Qué se mira, con el nombre que le da el archivo."""

    ANY = "none"
    WHOLE = "whole"
    DECIMAL = "decimal"
    LIST = "list"
    DATE = "date"
    TIME = "time"
    LENGTH = "textLength"
    CUSTOM = "custom"


class Severity(Enum):
    """Qué pasa con lo que no cumple: no entra, se pregunta o solo se avisa."""

    STOP = "stop"
    WARNING = "warning"
    INFORMATION = "information"


@dataclass(frozen=True, slots=True)
class Message:
    title: str = ""
    text: str = ""


@dataclass(frozen=True, slots=True)
class Validation:
    """
    Una regla y sus celdas. formulas están escritas para la primera: la fila y la columna menores
    entre todas las zonas.
    """

    kind: CheckKind
    areas: tuple[Area, ...]
    operator: str = "between"
    formulas: tuple[str, ...] = ()
    # Los elementos de una lista escrita en la propia regla; None si salen de una fórmula.
    items: tuple[str, ...] | None = None
    allows_blank: bool = False
    has_arrow: bool = True
    # None: no avisa, y entra cualquier cosa.
    severity: Severity | None = None
    error: Message = Message()
    # Lo que se muestra al elegir la celda.
    prompt: Message | None = None

    def covers(self, row: int, column: int) -> bool:
        return any(
            area.top <= row <= area.bottom and area.left <= column <= area.right
            for area in self.areas
        )


def rule_at(rules: Iterable[Validation], row: int, column: int) -> Validation | None:
    """La regla de una celda. Excel no deja que dos se crucen."""
    return next((rule for rule in rules if rule.covers(row, column)), None)
