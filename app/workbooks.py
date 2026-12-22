"""Casos de uso con libros. Las puertas de entrada solo conocen lo que hay aquí."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from domain.sheets.cells import Formula, Sheet, Value
from domain.sheets.editing import EditError, set_cell
from domain.sheets.workbook import WorkbookInfo
from services.files.workbook_files import WorkbookFileError, read_workbook, write_new_workbook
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

    def __init__(self, package: Package) -> None:
        self._package = package
        self._strings: list[str] | None = None
        self._sheets: dict[int, Sheet] = {}
        # Celdas editadas desde el último guardado, por hoja.
        self._changed: dict[int, set[tuple[int, int]]] = {}
        self._formulas_moved = False
        self.info: WorkbookInfo = read_workbook_info(package)

    def sheet(self, index: int) -> Sheet:
        """Hoja por su posición entre las pestañas, desde 0. Una de gráfico sale vacía."""
        if index not in self._sheets:
            self._sheets[index] = self._read(index)
        return self._sheets[index]

    def _read(self, index: int) -> Sheet:
        info = self.info.sheets[index]
        if not info.has_cells:
            return Sheet()
        part = self._package.parts.get(info.part)
        try:
            if part is None:
                raise PackageError("falta el contenido de una hoja")
            if self._strings is None:
                self._strings = read_shared_strings(self._package)
            sheet = read_sheet(part.data, self._strings)
            sheet.tables = read_tables(self._package, info.part)
            return sheet
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo leer la hoja {info.name}: {exc}.") from exc

    def set_cell(self, index: int, row: int, column: int, content: Value | Formula) -> None:
        """Edita una celda en memoria; EditError si no se puede. None borra su contenido."""
        if not self.info.sheets[index].has_cells:
            raise EditError("Una hoja de gráfico no tiene celdas.")
        sheet = self.sheet(index)
        old = sheet.cell(row, column)
        had_formula = old is not None and old.formula is not None
        changed = set_cell(sheet, row, column, content)
        if changed:
            self._changed.setdefault(index, set()).update(changed)
            self._formulas_moved |= had_formula != isinstance(content, Formula)

    def save_copy(self, target: Path) -> None:
        """Guarda en un archivo nuevo. Solo cambian las hojas editadas y lo que depende de ellas."""
        try:
            package = self._patched()
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo guardar {target.name}: {exc}.") from exc
        write_new_workbook(package, target)
        self._package = package
        self._changed.clear()
        self._formulas_moved = False

    def _patched(self) -> Package:
        """El paquete con las ediciones puestas. El que está abierto no cambia."""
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
        return OpenWorkbook(package)
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo abrir {path.name}: {exc}.") from exc


def copy_workbook(source: Path, target: Path) -> int:
    """Abre un libro y lo guarda sin cambios en un archivo nuevo. Devuelve cuántas partes tiene."""
    package = read_workbook(source)
    write_new_workbook(package, target)
    return len(package.parts)
