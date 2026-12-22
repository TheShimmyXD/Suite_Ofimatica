"""Casos de uso con libros. Las puertas de entrada solo conocen lo que hay aquí."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path

from app.calculation import Calculation, load_calculation
from domain.formulas.inspection import linked_books_in
from domain.sheets.cells import Formula, Sheet, Value
from domain.sheets.editing import EditError, set_cell
from domain.sheets.workbook import WorkbookInfo
from services.files.workbook_files import (
    WorkbookFileError,
    read_workbook,
    replace_workbook,
    write_new_workbook,
)
from services.formulas.engine import FormulaEngineError
from services.formulas.syntax import FormulaSyntaxError, check_syntax
from services.ooxml.package import Package, PackageError
from services.ooxml.recalculation import (
    drop_calculation_chain,
    has_formulas,
    request_recalculation,
)
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.sheet_writer import patch_sheet
from services.ooxml.workbook_reader import read_shared_strings, read_tables, read_workbook_info

__all__ = ["EditError", "OpenWorkbook", "WorkbookFileError", "copy_workbook", "open_workbook"]


class OpenWorkbook:
    """Un libro abierto. Cada hoja se lee la primera vez que se pide."""

    def __init__(self, package: Package, path: Path) -> None:
        self._package = package
        self.path = path
        # El respaldo guarda el libro como estaba al abrirlo, no como quedó en cada guardado.
        self._backed_up = False
        self._strings: list[str] | None = None
        self._sheets: dict[int, Sheet] = {}
        # Celdas editadas desde el último guardado, por hoja.
        self._changed: dict[int, set[tuple[int, int]]] = {}
        self._formulas_moved = False
        # El motor carga el libro como se abrió, y después recibe las celdas editadas.
        self._opened = package
        self._calculation: Calculation | None = None
        self._unsent: set[tuple[int, int, int]] = set()
        self.info: WorkbookInfo = read_workbook_info(package)

    def sheet(self, index: int) -> Sheet:
        """Hoja por su posición entre las pestañas, desde 0. Una de gráfico sale vacía."""
        if index not in self._sheets:
            self._sheets[index] = self._read(index, self._package)
        return self._sheets[index]

    def _read(self, index: int, package: Package) -> Sheet:
        info = self.info.sheets[index]
        if not info.has_cells:
            return Sheet()
        part = package.parts.get(info.part)
        try:
            if part is None:
                raise PackageError("falta el contenido de una hoja")
            if self._strings is None:
                self._strings = read_shared_strings(package)
            sheet = read_sheet(part.data, self._strings)
            sheet.tables = read_tables(package, info.part)
            return sheet
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo leer la hoja {info.name}: {exc}.") from exc

    def set_cell(self, index: int, row: int, column: int, content: Value | Formula) -> None:
        """Edita una celda en memoria; EditError si no se puede. None borra su contenido."""
        if not self.info.sheets[index].has_cells:
            raise EditError("Una hoja de gráfico no tiene celdas.")
        if isinstance(content, Formula) and content.text.strip():
            self._check_formula(content.text)
        sheet = self.sheet(index)
        old = sheet.cell(row, column)
        had_formula = old is not None and old.formula is not None
        changed = set_cell(sheet, row, column, content)
        if changed:
            self._changed.setdefault(index, set()).update(changed)
            self._formulas_moved |= had_formula != isinstance(content, Formula)
            self._unsent.add((index, row, column))

    def _check_formula(self, text: str) -> None:
        """EditError si, con esa fórmula guardada, Excel no abriría el libro."""
        try:
            check_syntax(text)
        except FormulaSyntaxError as exc:
            raise EditError(str(exc)) from exc
        if any(not 1 <= number <= self.info.linked_books for number in linked_books_in(text)):
            raise EditError("La fórmula usa un libro enlazado que este libro no tiene.")

    def load_formulas(self) -> Calculation:
        """El motor de fórmulas con las ediciones puestas. La primera vez lee todas las hojas."""
        try:
            if self._calculation is None:
                self._calculation = self._start_calculation()
            for index, row, column in self._unsent:
                cell = self._sheets[index].rows[row][column]
                self._calculation.edit(index, row, column, cell)
        except (FormulaEngineError, PackageError) as exc:
            raise WorkbookFileError(f"No se pudo calcular {self.path.name}: {exc}.") from exc
        self._unsent.clear()
        return self._calculation

    def recalculate(self, now: datetime | None = None) -> dict[int, set[tuple[int, int]]]:
        """
        Recalcula lo que depende de las celdas editadas y de la fecha, que si no se da es la de
        ahora. Devuelve qué fórmulas cambiaron. Al abrir, pone al día las de TODAY.
        """
        calculation = self.load_formulas()
        try:
            return calculation.recalculate(self._sheets, now)
        except FormulaEngineError as exc:
            raise WorkbookFileError(f"No se pudo calcular {self.path.name}: {exc}.") from exc

    def _start_calculation(self) -> Calculation:
        edited = {index for index, _, _ in self._unsent}
        sheets = {
            i: self._read(i, self._opened) if i in edited else self.sheet(i)
            for i, info in enumerate(self.info.sheets)
            if info.has_cells
        }
        return load_calculation(self._opened, self.info.sheets, sheets, self.info.saved_at)

    @property
    def has_changes(self) -> bool:
        return bool(self._changed)

    def save(self) -> None:
        """Guarda sobre el mismo archivo, con respaldo. Sin ediciones no toca el disco."""
        if not self.has_changes:
            return
        package = self._patched(self.path)
        replace_workbook(self.path, self._package, package, backup=not self._backed_up)
        self._backed_up = True
        self._mark_saved(package)

    def save_as(self, target: Path) -> None:
        """Guarda en un archivo nuevo, y el libro abierto pasa a ser ese."""
        package = self._patched(target)
        write_new_workbook(package, target)
        self.path = target
        self._backed_up = False
        self._mark_saved(package)

    def _mark_saved(self, package: Package) -> None:
        self._package = package
        self._changed.clear()
        self._formulas_moved = False

    def _patched(self, target: Path) -> Package:
        """El paquete con las ediciones puestas. El que está abierto no cambia."""
        try:
            return self._apply_changes()
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo guardar {target.name}: {exc}.") from exc

    def _apply_changes(self) -> Package:
        package = Package(dict(self._package.parts))
        for index, positions in self._changed.items():
            name, sheet = self.info.sheets[index].part, self._sheets[index]
            part = package.parts[name]
            cells = {(row, column): sheet.rows[row][column] for row, column in positions}
            package.parts[name] = replace(part, data=patch_sheet(part.data, cells))
        if self._formulas_moved:
            drop_calculation_chain(package)
        if self._changed and has_formulas(package):
            request_recalculation(package)
        return package


def open_workbook(path: Path) -> OpenWorkbook:
    package = read_workbook(path)
    try:
        return OpenWorkbook(package, path)
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo abrir {path.name}: {exc}.") from exc


def copy_workbook(source: Path, target: Path) -> int:
    """Abre un libro y lo guarda sin cambios en un archivo nuevo. Devuelve cuántas partes tiene."""
    package = read_workbook(source)
    write_new_workbook(package, target)
    return len(package.parts)
