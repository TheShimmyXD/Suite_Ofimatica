"""Pasa un libro al motor de fórmulas, recalcula tras cada edición y dice qué no se calcula."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from domain.formulas.inspection import Problem, Unsupported, find_unsupported, formulas_in
from domain.sheets.cells import Cell, CellError, FormulaKind, Sheet
from domain.sheets.references import Area
from domain.sheets.workbook import SheetInfo
from services.formulas.engine import FormulaEngine, SupportCheck
from services.formulas.excel_rules import to_engine
from services.ooxml.formula_text import rewrite_formulas
from services.ooxml.package import Package
from services.ooxml.sheet_writer import patch_sheet

logger = logging.getLogger(__name__)

# Para un libro que no dice cuándo se guardó: un día lejano, para que hoy siempre sea otro.
_LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)

Position = tuple[int, int]
Positions = dict[Position, Unsupported]


@dataclass(slots=True)
class Calculation:
    """El motor con el libro dentro, ya calculado. Las hojas van por su posición, desde 0."""

    infos: tuple[SheetInfo, ...]
    engine: FormulaEngine
    check: SupportCheck
    # Fórmulas que el motor ve como un número o un texto fijo: el último valor de Excel, o un
    # error si se acaban de escribir. La ventana debe marcarlas.
    kept: dict[int, Positions]
    # Fórmulas en el motor al cargar el libro.
    loaded: int
    # Fórmulas que dependen de sí mismas: conservan su valor y la ventana debe avisar.
    circular: set[tuple[int, Position]] = field(default_factory=set)
    # Editadas desde el último cálculo: el motor calla las que dan lo mismo que había antes.
    _edited: set[tuple[int, Position]] = field(default_factory=set)
    # Las que hay que comparar con el motor en el próximo cálculo, aunque él no las anuncie.
    _unchecked: set[tuple[int, Position]] = field(default_factory=set)

    def edit(self, index: int, row: int, column: int, cell: Cell) -> None:
        """
        Pasa al motor una celda editada. Una fórmula sin soporte recién escrita no tiene un valor
        de Excel: entra como error, para que lo que depende de ella no la tome por vacía.
        """
        kept = self.kept.setdefault(index, {})
        kept.pop((row, column), None)
        self.circular.discard((index, (row, column)))
        self._edited.add((index, (row, column)))
        content = cell.formula or cell.value
        if cell.formula is not None and (reason := self.check(cell.formula.text)):
            kept[row, column] = reason
            content = cell.value if cell.value is not None else _value_until_excel(reason)
        self.engine.edit(self.infos[index].name, row, column, content)

    def recalculate(
        self, sheets: dict[int, Sheet], now: datetime | None = None
    ) -> dict[int, set[Position]]:
        """
        Calcula lo que depende de lo editado o de la fecha y pone los resultados en las hojas.

        Devuelve las celdas con fórmula que cambiaron, por hoja. Las demás conservan el valor
        que guardó Excel, aunque el motor diera otro al cargar el libro.
        """
        indexes = {info.name: index for index, info in enumerate(self.infos)}
        spots = {
            (indexes[name], (row, column))
            for name, area in self.engine.calculate(now)
            for row in range(area.top, area.bottom + 1)
            for column in range(area.left, area.right + 1)
        }
        arrays: dict[int, list[Area]] = {}
        changed: dict[int, set[Position]] = {}
        for index, position in spots | self._edited | self._unchecked:
            sheet = sheets[index]
            cell = sheet.cell(*position)
            if cell is None or cell.formula is None:
                # Sin fórmula propia solo cuenta si recibe un resultado de una matriz.
                if index not in arrays:
                    arrays[index] = array_areas(sheet)
                spot = Area(*position, *position)
                if not any(area.overlaps(spot) for area in arrays[index]):
                    continue
            elif position in self.kept.get(index, {}) and (index, position) not in self._edited:
                continue
            # El motor anuncia siempre las que dependen del rango de INDIRECT, aunque den igual.
            if self._update(index, sheet, *position) or (index, position) in self._edited:
                changed.setdefault(index, set()).add(position)
        self._edited.clear()
        self._unchecked.clear()
        return changed

    def _update(self, index: int, sheet: Sheet, row: int, column: int) -> bool:
        """Pone en su celda el resultado del motor. True si no era el que tenía."""
        cell = sheet.cell(row, column)
        name, spot = self.infos[index].name, (index, (row, column))
        value = self.engine.value(name, row, column)
        self.circular.discard(spot)
        if isinstance(value, CellError) and self.engine.is_circular(name, row, column):
            # Como Excel: el valor que tenía, o 0 si la fórmula es nueva.
            self.circular.add(spot)
            value = 0.0 if cell is None or cell.value is None else cell.value
        old = cell or Cell(style=sheet.style_at(row, column))
        sheet.rows.setdefault(row, {})[column] = replace(old, value=value)
        return type(value) is not type(old.value) or value != old.value

    def find_circular(self, sheets: dict[int, Sheet]) -> None:
        """Marca las que ya eran circulares en el libro, sin tocar sus valores."""
        self.circular = {
            (index, position)
            for index, sheet in sheets.items()
            for position, _, _ in formulas_in(sheet)
            if self.engine.is_circular(self.infos[index].name, *position)
        }

    def fill_missing(self, sheets: dict[int, Sheet]) -> None:
        """
        Pide el resultado de las fórmulas que el archivo trae sin él, como lo hace Excel al
        abrir: las deja así un programa que escribe fórmulas y no las calcula.
        """
        self._edited |= {
            (index, position)
            for index, sheet in sheets.items()
            for position, _, _ in formulas_in(sheet)
            if sheet.cell(*position).value is None and position not in self.kept.get(index, {})
        }

    def check_all(self, sheets: dict[int, Sheet]) -> None:
        """
        Hace que el próximo cálculo compare cada fórmula con su valor guardado: tras insertar o
        borrar, el archivo trae los resultados de antes y el motor cargó ya con el cambio.
        """
        for index, sheet in sheets.items():
            self._unchecked |= {(index, position) for position, _, _ in formulas_in(sheet)}
            for area in array_areas(sheet):
                self._unchecked |= {
                    (index, (row, column))
                    for row in range(area.top, area.bottom + 1)
                    for column in range(area.left, area.right + 1)
                }

    def reasons(self) -> Counter[str]:
        """Cuántas fórmulas quedan sin calcular por cada motivo."""
        return Counter(str(reason) for cells in self.kept.values() for reason in cells.values())


def load_calculation(
    package: Package,
    infos: tuple[SheetInfo, ...],
    sheets: dict[int, Sheet],
    saved_at: datetime | None = None,
) -> Calculation:
    """
    Carga las fórmulas en el motor y las calcula.

    Las que no se pueden calcular entran con el último valor que guardó Excel, para que las
    que dependen de ellas sigan bien. El paquete que se guarda en el disco no cambia. Se calcula
    con la fecha en que se guardó: así el primer recalculate cambia solo lo que cambió desde ese
    día.
    """
    check = SupportCheck()
    kept = _find_kept(sheets, check)
    engine = FormulaEngine(_for_engine(package, infos, sheets, kept))
    if engine.broken_names:
        # Qué nombres fallan solo se sabe tras cargar; si alguna fórmula los usa, se repite.
        check = SupportCheck(engine.broken_names)
        again = _find_kept(sheets, check)
        if again != kept:
            kept = again
            engine = FormulaEngine(_for_engine(package, infos, sheets, kept))
    loaded = sum(
        engine.has_formula(infos[index].name, *position)
        for index, sheet in sheets.items()
        for position, _, _ in formulas_in(sheet)
        if position not in kept[index]
    )
    logger.info("Fórmulas: %d en el motor, %d sin soporte", loaded, sum(map(len, kept.values())))
    calculation = Calculation(infos, engine, check, kept, loaded)
    engine.calculate(saved_at or _LONG_AGO)
    calculation.find_circular(sheets)
    calculation.fill_missing(sheets)
    return calculation


def _value_until_excel(reason: Unsupported) -> CellError:
    """Lo que muestra una fórmula nueva que solo Excel sabrá calcular."""
    return CellError("#REF!" if reason.problem is Problem.OTHER_WORKBOOK else "#NAME?")


def array_areas(sheet: Sheet) -> list[Area]:
    """Dónde pone sus resultados cada fórmula matricial de la hoja."""
    return [
        cell.formula.area
        for cells in sheet.rows.values()
        for cell in cells.values()
        if cell.formula is not None
        and cell.formula.kind is FormulaKind.ARRAY
        and cell.formula.area is not None
    ]


def _find_kept(sheets: dict[int, Sheet], check: SupportCheck) -> dict[int, Positions]:
    return {index: find_unsupported(sheet, check) for index, sheet in sheets.items()}


def _to_engine(text: str, is_array: bool) -> str:
    return to_engine(text, is_array=is_array)


def _for_engine(
    package: Package,
    infos: tuple[SheetInfo, ...],
    sheets: dict[int, Sheet],
    kept: dict[int, Positions],
) -> bytes:
    """Copia del libro con las reglas de Excel puestas y con esas fórmulas como su valor."""
    result = Package(dict(package.parts))
    for index, positions in kept.items():
        name = infos[index].part
        part, rows = result.parts[name], sheets[index].rows
        cells = {(r, c): replace(rows[r][c], formula=None) for r, c in positions}
        data = rewrite_formulas(patch_sheet(part.data, cells), _to_engine)
        result.parts[name] = replace(part, data=data)
    return result.to_bytes()
