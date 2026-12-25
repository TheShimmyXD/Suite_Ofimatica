"""
Qué fórmulas cambian con las filas ocultas (medido en Excel el 2026-12-25, excel_subtotals.json).

SUBTOTALES de 101 a 111 y AGREGAR con una opción impar no cuentan ninguna fila oculta. SUBTOTALES
de 1 a 11 solo las cuenta si la hoja no está filtrada: con un filtro que tenga alguna condición,
de la hoja o de una de sus tablas, da lo mismo que con 100 más, también por las que se ocultaron a
mano o están fuera de la lista.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from domain.formulas.areas import areas_in
from domain.formulas.inspection import functions_in, names_in

_LOOK_AT_ROWS = {"SUBTOTAL", "AGGREGATE", "_XLFN.AGGREGATE"}


def looks_at_rows(text: str) -> bool:
    """Si su resultado puede cambiar al ocultar o mostrar una fila."""
    # Mirar primero el texto evita separar en palabras todas las fórmulas del libro.
    upper = text.upper()
    return ("SUBTOTAL" in upper or "AGGREGATE" in upper) and bool(
        functions_in(text) & _LOOK_AT_ROWS
    )


@dataclass(frozen=True, slots=True)
class FilteredSheets:
    """Las hojas con un filtro que tiene alguna condición, y los nombres y tablas que van a ellas."""

    sheets: frozenset[str] = frozenset()
    words: frozenset[str] = frozenset()

    @classmethod
    def of(cls, sheets: Iterable[str], names: Iterable[tuple[str, str]]) -> FilteredSheets:
        """names son los nombres definidos y las tablas, cada uno con las celdas a las que va."""
        found = frozenset(sheet.upper() for sheet in sheets)
        words = {
            name.upper()
            for name, text in names
            if any(sheet and sheet.upper() in found for sheet, _ in areas_in(text))
        }
        return cls(found, frozenset(words))

    def are_used(self, text: str, own: str) -> bool:
        """Si la fórmula, escrita en la hoja own, lee alguna de esas hojas."""
        if not self.sheets:
            return False
        if self.words & names_in(text):
            return True
        used = {(sheet or own).upper() for sheet, _ in areas_in(text)}
        # Sin una celda a la vista, como en INDIRECT("A1:A9"), se toma la suya.
        return bool((used or {own.upper()}) & self.sheets)
