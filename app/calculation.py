"""Pasa un libro al motor de fórmulas, recalcula tras cada edición y dice qué no se calcula."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from app.hidden_rows import RowState, read_row_state
from domain.formulas.hidden_rows import looks_at_rows
from domain.formulas.inspection import Problem, Unsupported, find_unsupported, formulas_in
from domain.sheets.cells import Cell, CellError, FormulaKind, Sheet, Value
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
    # Las filas ocultas y los filtros que el motor leyó al cargar: después no los puede cambiar.
    rows: RowState
    # Si alguna fórmula del libro mira las filas ocultas.
    looks_at_rows: bool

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
        is_filtered = False
        if cell.formula is not None and looks_at_rows(cell.formula.text):
            self.looks_at_rows = True
            is_filtered = self.rows.filtered.are_used(cell.formula.text, self.infos[index].name)
        self.engine.edit(self.infos[index].name, row, column, content, is_filtered=is_filtered)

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
            (indexes[name], spot)
            for name, area in self.engine.calculate(now)
            for spot in _spots(area)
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

    def take_over(self, old: Calculation, sheets: dict[int, Sheet]) -> None:
        """
        Sigue donde iba old, que cargó el mismo libro con otras filas ocultas: revisa solo lo que
        ahora da distinto, también por lo que a old le faltaba calcular. Lo que da igual en los
        dos conserva el valor que guardó Excel.
        """
        self._unchecked |= old._unchecked | {
            (index, spot)
            for index, spot in _formula_spots(sheets)
            if self._value(index, spot) != old._value(index, spot)
        }
        for index, spot in old._edited:
            self.edit(index, *spot, sheets[index].cell(*spot) or Cell())

    def _value(self, index: int, spot: Position) -> tuple[type, Value]:
        """Con su tipo: para Python, 1 y VERDADERO son iguales."""
        value = self.engine.value(self.infos[index].name, *spot)
        return type(value), value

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
        self._unchecked.update(_formula_spots(sheets))

    def count_loaded(self, sheets: dict[int, Sheet]) -> int:
        """Cuántas fórmulas tiene el motor. Preguntarle por cada una tarda: 5 s con 10 000."""
        return sum(
            self.engine.has_formula(self.infos[index].name, *position)
            for index, sheet in sheets.items()
            for position, _, _ in formulas_in(sheet)
            if position not in self.kept.get(index, {})
        )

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
    check, rows = SupportCheck(), read_row_state(package, infos, sheets)
    kept = _find_kept(sheets, check)
    engine = FormulaEngine(_for_engine(package, infos, sheets, kept, rows))
    if engine.broken_names:
        # Qué nombres fallan solo se sabe tras cargar; si alguna fórmula los usa, se repite.
        check = SupportCheck(engine.broken_names)
        again = _find_kept(sheets, check)
        if again != kept:
            kept = again
            engine = FormulaEngine(_for_engine(package, infos, sheets, kept, rows))
    logger.info("Libro en el motor, con %d fórmulas sin soporte", sum(map(len, kept.values())))
    looks = _any_looks_at_rows(sheets)
    calculation = Calculation(infos, engine, check, kept, rows, looks)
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


def _spots(area: Area) -> Iterator[Position]:
    for row in range(area.top, area.bottom + 1):
        for column in range(area.left, area.right + 1):
            yield row, column


def _formula_spots(sheets: dict[int, Sheet]) -> Iterator[tuple[int, Position]]:
    """Las celdas con fórmula, y las que reciben un resultado de una matriz."""
    for index, sheet in sheets.items():
        for position, _, _ in formulas_in(sheet):
            yield index, position
        for area in array_areas(sheet):
            for spot in _spots(area):
                yield index, spot


def _any_looks_at_rows(sheets: dict[int, Sheet]) -> bool:
    """Sin los nombres definidos: el motor no admite estas funciones dentro de uno."""
    return any(
        looks_at_rows(text) for sheet in sheets.values() for _, _, text in formulas_in(sheet)
    )


def _to_engine(rows: RowState, own: str) -> Callable[[str, bool], str]:
    """Pasa al motor las fórmulas de la hoja own."""

    def change(text: str, is_array: bool) -> str:
        is_filtered = looks_at_rows(text) and rows.filtered.are_used(text, own)
        return to_engine(text, is_array=is_array, is_filtered=is_filtered)

    return change


def _for_engine(
    package: Package,
    infos: tuple[SheetInfo, ...],
    sheets: dict[int, Sheet],
    kept: dict[int, Positions],
    row_state: RowState,
) -> bytes:
    """Copia del libro con las reglas de Excel puestas y con esas fórmulas como su valor."""
    result = Package(dict(package.parts))
    for index, positions in kept.items():
        name = infos[index].part
        part, rows = result.parts[name], sheets[index].rows
        cells = {(r, c): replace(rows[r][c], formula=None) for r, c in positions}
        data = rewrite_formulas(
            patch_sheet(part.data, cells), _to_engine(row_state, infos[index].name)
        )
        result.parts[name] = replace(part, data=data)
    return result.to_bytes()
