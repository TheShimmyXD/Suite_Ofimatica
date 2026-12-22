"""Casos de uso con libros. Las puertas de entrada solo conocen lo que hay aquí."""

from __future__ import annotations

from pathlib import Path

from services.files.workbook_files import WorkbookFileError, read_workbook, write_new_workbook

__all__ = ["WorkbookFileError", "copy_workbook"]


def copy_workbook(source: Path, target: Path) -> int:
    """Abre un libro y lo guarda sin cambios en un archivo nuevo. Devuelve cuántas partes tiene."""
    package = read_workbook(source)
    write_new_workbook(package, target)
    return len(package.parts)
