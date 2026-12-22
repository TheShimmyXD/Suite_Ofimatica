"""Casos de uso con libros. Las puertas de entrada solo conocen lo que hay aquí."""

from __future__ import annotations

from pathlib import Path

from domain.sheets.cells import Sheet
from domain.sheets.workbook import WorkbookInfo
from services.files.workbook_files import WorkbookFileError, read_workbook, write_new_workbook
from services.ooxml.package import Package, PackageError
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.workbook_reader import read_shared_strings, read_workbook_info

__all__ = ["OpenWorkbook", "WorkbookFileError", "copy_workbook", "open_workbook"]


class OpenWorkbook:
    """Un libro abierto. Cada hoja se lee la primera vez que se pide."""

    def __init__(self, package: Package) -> None:
        self._package = package
        self._strings: list[str] | None = None
        self._sheets: dict[int, Sheet] = {}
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
            return read_sheet(part.data, self._strings)
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo leer la hoja {info.name}: {exc}.") from exc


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
