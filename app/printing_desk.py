"""Lo que la ventana pide para imprimir: cuántas páginas salen y el PDF."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.desk import WorkbookDesk
from app.desk_views import DeskError
from app.printing import PrintError, export_pdf, print_sheets
from app.workbooks import OpenWorkbook
from domain.sheets.workbook import Visibility
from services.printing.pdf_file import PdfFileError, write_pdf

_SUFFIX = ".pdf"


@dataclass(frozen=True, slots=True)
class SheetPagesView:
    """scale es el porcentaje con que se imprime, ya con el ajuste a páginas."""

    sheet: int
    pages: int
    scale: int


@dataclass(frozen=True, slots=True)
class ExportedView:
    path: str
    name: str
    pages: int


class PrintingDesk:
    """Todo sale del libro abierto, con sus cambios sin guardar."""

    def __init__(self, desk: WorkbookDesk) -> None:
        self._desk = desk

    def pages(self, sheets: Sequence[int] | None = None) -> list[SheetPagesView]:
        """Sin sheets, las hojas a la vista. Las que no tienen nada que imprimir no salen."""

        def count(book: OpenWorkbook) -> list[SheetPagesView]:
            return [
                SheetPagesView(sheet.index, len(sheet.layout.pages), sheet.layout.scale)
                for sheet in print_sheets(book, _wanted(book, sheets))
            ]

        return self._desk.read(0, count)

    def export(self, path: Path, sheets: Sequence[int] | None = None) -> ExportedView:
        if path.suffix.casefold() != _SUFFIX:
            # Así no se escribe un PDF encima de un libro.
            raise DeskError("El nombre del archivo debe terminar en .pdf.")

        def draw(book: OpenWorkbook) -> tuple[bytes, int]:
            wanted = _wanted(book, sheets)
            pages = sum(len(sheet.layout.pages) for sheet in print_sheets(book, wanted))
            return export_pdf(book, wanted, book.path.stem), pages

        try:
            raw, pages = self._desk.read(0, draw)
            write_pdf(raw, path)
        except (PrintError, PdfFileError) as exc:
            raise DeskError(str(exc)) from exc
        return ExportedView(str(path), path.name, pages)


def _wanted(book: OpenWorkbook, sheets: Sequence[int] | None) -> list[int]:
    """Las pedidas, en el orden de las pestañas. Una hoja de gráfico no tiene celdas."""
    known = book.info.sheets
    if sheets is None:
        sheets = [i for i, sheet in enumerate(known) if sheet.visibility is Visibility.VISIBLE]
    if any(not 0 <= index < len(known) for index in sheets):
        raise DeskError("El libro no tiene esa hoja.")
    return [index for index in sorted(set(sheets)) if known[index].has_cells]
