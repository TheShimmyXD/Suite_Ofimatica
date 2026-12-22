"""Pasa un libro al motor de fórmulas y dice cuáles se quedan sin calcular."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, replace

from domain.formulas.inspection import Unsupported, find_unsupported, formulas_in
from domain.sheets.cells import Sheet
from domain.sheets.workbook import SheetInfo
from services.formulas.engine import FormulaEngine, SupportCheck
from services.ooxml.package import Package
from services.ooxml.sheet_writer import patch_sheet

logger = logging.getLogger(__name__)

Positions = dict[tuple[int, int], Unsupported]


@dataclass(frozen=True, slots=True)
class Calculation:
    """El motor con el libro dentro. Las hojas van por su posición, desde 0."""

    engine: FormulaEngine
    # Fórmulas que el motor ve como un número o un texto fijo: el último valor de Excel.
    kept: dict[int, Positions]
    loaded: int

    def reasons(self) -> Counter[str]:
        """Cuántas fórmulas quedan sin calcular por cada motivo."""
        return Counter(str(reason) for cells in self.kept.values() for reason in cells.values())


def load_calculation(
    package: Package, infos: tuple[SheetInfo, ...], sheets: dict[int, Sheet]
) -> Calculation:
    """
    Carga las fórmulas en el motor.

    Las que no se pueden calcular entran con el último valor que guardó Excel, para que las
    que dependen de ellas sigan bien. El paquete que se guarda en el disco no cambia.
    """
    kept = _find_kept(sheets, SupportCheck())
    engine = FormulaEngine(_without(package, infos, sheets, kept).to_bytes())
    if engine.broken_names:
        # Qué nombres fallan solo se sabe tras cargar; si alguna fórmula los usa, se repite.
        again = _find_kept(sheets, SupportCheck(engine.broken_names))
        if again != kept:
            kept = again
            engine = FormulaEngine(_without(package, infos, sheets, kept).to_bytes())
    loaded = sum(
        engine.has_formula(infos[index].name, *position)
        for index, sheet in sheets.items()
        for position, _, _ in formulas_in(sheet)
        if position not in kept[index]
    )
    logger.info("Fórmulas: %d en el motor, %d sin soporte", loaded, sum(map(len, kept.values())))
    return Calculation(engine, kept, loaded)


def _find_kept(sheets: dict[int, Sheet], check: SupportCheck) -> dict[int, Positions]:
    return {index: find_unsupported(sheet, check) for index, sheet in sheets.items()}


def _without(
    package: Package,
    infos: tuple[SheetInfo, ...],
    sheets: dict[int, Sheet],
    kept: dict[int, Positions],
) -> Package:
    """Copia del paquete donde esas fórmulas ya son solo su valor."""
    result = Package(dict(package.parts))
    for index, positions in kept.items():
        if positions:
            name = infos[index].part
            part, rows = result.parts[name], sheets[index].rows
            cells = {(r, c): replace(rows[r][c], formula=None) for r, c in positions}
            result.parts[name] = replace(part, data=patch_sheet(part.data, cells))
    return result
