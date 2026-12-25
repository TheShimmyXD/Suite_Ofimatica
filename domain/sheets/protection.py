"""La protección de una hoja, como está en su archivo (ECMA-376, parte 1, 18.3.1.85)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum

from domain.sheets.cells import Sheet
from domain.sheets.protection_key import ProtectionKey
from domain.sheets.references import Area


class Permission(StrEnum):
    """Lo que se puede hacer sin quitar la protección. El valor es su atributo en el archivo."""

    SELECT_LOCKED = "selectLockedCells"
    SELECT_UNLOCKED = "selectUnlockedCells"
    FORMAT_CELLS = "formatCells"
    FORMAT_COLUMNS = "formatColumns"
    FORMAT_ROWS = "formatRows"
    INSERT_COLUMNS = "insertColumns"
    INSERT_ROWS = "insertRows"
    INSERT_LINKS = "insertHyperlinks"
    DELETE_COLUMNS = "deleteColumns"
    DELETE_ROWS = "deleteRows"
    SORT = "sort"
    FILTER = "autoFilter"
    PIVOT_TABLES = "pivotTables"
    OBJECTS = "objects"
    SCENARIOS = "scenarios"


# En el archivo cada atributo dice qué se impide. Estos se permiten si no se nombran.
ALLOWED_BY_DEFAULT = frozenset(
    (
        Permission.SELECT_LOCKED,
        Permission.SELECT_UNLOCKED,
        Permission.OBJECTS,
        Permission.SCENARIOS,
    )
)


@dataclass(frozen=True, slots=True)
class EditableRange:
    """Celdas bloqueadas que se pueden editar igual; si hay clave, después de darla."""

    name: str
    areas: tuple[Area, ...]
    key: ProtectionKey | None = None


@dataclass(frozen=True, slots=True)
class SheetProtection:
    """key es None si se quita sin clave."""

    allowed: frozenset[Permission]
    key: ProtectionKey | None = None
    ranges: tuple[EditableRange, ...] = ()

    def allows(self, permission: Permission) -> bool:
        return permission in self.allowed

    def opens(self, area: Area) -> bool:
        """Si todas esas celdas están en rangos que se editan sin clave, aunque estén bloqueadas."""
        free = (one for item in self.ranges if item.key is None for one in item.areas)
        return any(one.contains(area) for one in free)


def locked_cell(
    sheet: Sheet, area: Area, protection: SheetProtection, is_locked: Callable[[int], bool]
) -> tuple[int, int] | None:
    """
    Una celda del área que no se puede editar, o None. is_locked lo dice de cada estilo. El área
    puede ser la hoja entera. En una combinada, Excel deja escribir si la primera es libre, y solo
    deja borrar si lo son todas.
    """
    bands = _column_bands(sheet)
    for row in _different(area.top, area.bottom, {*sheet.rows, *sheet.row_formats}):
        for column in _different(area.left, area.right, bands | sheet.rows.get(row, {}).keys()):
            spot = Area(row, column, row, column)
            if not is_locked(sheet.style_at(row, column)) or protection.opens(spot):
                continue
            return row, column
    return None


def _different(first: int, last: int, known: Iterable[int]) -> list[int]:
    """
    Las filas o columnas que hay que mirar entre first y last: las conocidas y una sola de las
    demás, que son todas iguales.
    """
    found = sorted({line for line in known if first <= line <= last})
    other = first
    for line in found:
        if line != other:
            break
        other += 1
    return found if other > last else sorted([*found, other])


def _column_bands(sheet: Sheet) -> set[int]:
    """Dónde empieza y dónde termina cada tramo de columnas iguales."""
    return {line for one in sheet.column_formats for line in (one.first, one.last + 1)}
