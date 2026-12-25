"""Un libro que se guarda como CSV: de su archivo a una hoja, y de la hoja a la vista al archivo."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.book_content import BookContent
from domain.delimited.sheet_rows import TooBigError, rows_of, sheet_name_for
from services.delimited.encoding import Encoding
from services.delimited.text_book import text_book
from services.delimited.text_files import (
    SUFFIX,
    TextFile,
    TextFormat,
    has_text_name,
    read_text_file,
    with_rows,
)
from services.files.workbook_files import (
    WorkbookFileError,
    overwrite_file,
    read_workbook,
    replace_known_file,
    write_new_file,
)
from services.ooxml.blank_book import FIRST_SHEET
from services.ooxml.package import Package

__all__ = [
    "Encoding",
    "TextFormat",
    "package_of",
    "read_book",
    "save_elsewhere",
    "save_over",
    "text_of",
    "text_path",
]


def read_book(path: Path, wanted: TextFormat | None = None) -> tuple[Package, TextFile | None]:
    """El libro de un archivo y, si es un CSV, cómo está escrito. Sin wanted, eso se busca."""
    text = read_text_file(path, wanted) if wanted or has_text_name(path) else None
    return (package_of(text, path), text) if text else (read_workbook(path), None)


def package_of(text: TextFile, path: Path) -> Package:
    """El libro de una hoja que se ve en la ventana."""
    name = sheet_name_for(path.stem) or FIRST_SHEET
    try:
        return text_book(text.records, text.layout.decimal, name, datetime.now())
    except TooBigError as exc:
        raise WorkbookFileError(f"No se pudo abrir {path.name}: {exc}.") from exc


def text_of(
    content: BookContent, index: int, old: TextFile | None, wanted: TextFormat, path: Path
) -> TextFile:
    """El CSV de una hoja. Lo que no es un valor (formatos, fórmulas, otras hojas) no cabe en él."""
    info = content.info
    if not info.sheets[index].has_cells:
        raise WorkbookFileError("Una hoja de gráfico no se puede guardar como CSV.")
    rows = rows_of(content.sheet(index), info.styles, wanted.decimal, info.uses_1904_dates)
    return with_rows(old, wanted, rows, path.name)


def save_over(path: Path, old: TextFile, new: TextFile, *, backup: bool) -> None:
    """Guarda en el archivo que se abrió, que debe seguir como estaba."""
    replace_known_file(path, old.raw, new.raw or b"", backup=backup)


def save_elsewhere(target: Path, new: TextFile, *, overwrite: bool) -> None:
    if overwrite and target.exists():
        overwrite_file(new.raw or b"", target)
    else:
        write_new_file(new.raw or b"", target)


def text_path(target: Path) -> Path:
    """La ruta con extensión de texto, puesta si falta."""
    return target if has_text_name(target) else target.with_name(target.name + SUFFIX)
