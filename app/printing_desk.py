"""Lo que la ventana pide para imprimir: cuántas páginas salen, cómo se ven, el PDF y la orden."""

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
from services.printing.printers import Printer, PrinterError, find_printers, send_to_printer

_SUFFIX = ".pdf"
MAX_COPIES = 999


@dataclass(frozen=True, slots=True)
class SheetPagesView:
    """scale es el porcentaje con que se imprime, ya con el ajuste a páginas."""

    sheet: int
    pages: int
    scale: int


@dataclass(frozen=True, slots=True)
class SentView:
    printer: str
    pages: int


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

    def preview(self, page: int, sheets: Sequence[int] | None = None) -> bytes:
        """El PDF de una sola página, contando desde 1 entre las de todas las hojas."""

        def draw(book: OpenWorkbook) -> bytes:
            return export_pdf(book, _wanted(book, sheets), book.path.stem, only=page)

        try:
            return self._desk.read(0, draw)
        except PrintError as exc:
            raise DeskError(str(exc)) from exc

    def export(self, path: Path, sheets: Sequence[int] | None = None) -> ExportedView:
        if path.suffix.casefold() != _SUFFIX:
            # Así no se escribe un PDF encima de un libro.
            raise DeskError("El nombre del archivo debe terminar en .pdf.")
        try:
            drawn = self._draw(sheets)
            write_pdf(drawn.raw, path)
        except (PrintError, PdfFileError) as exc:
            raise DeskError(str(exc)) from exc
        return ExportedView(str(path), path.name, drawn.pages)

    def printers(self) -> list[Printer]:
        return find_printers()

    def send(self, printer: str, copies: int, sheets: Sequence[int] | None = None) -> SentView:
        """Imprime. El libro queda libre antes de hablar con la impresora."""
        if not 1 <= copies <= MAX_COPIES:
            raise DeskError(f"Las copias van de 1 a {MAX_COPIES}.")
        if printer not in {found.name for found in find_printers()}:
            raise DeskError("Esa impresora ya no está en el sistema.")
        try:
            drawn = self._draw(sheets)
            send_to_printer(drawn.raw, printer, copies, drawn.title, drawn.paper)
        except (PrintError, PrinterError) as exc:
            raise DeskError(str(exc)) from exc
        return SentView(printer, drawn.pages)

    def _draw(self, sheets: Sequence[int] | None) -> _Drawn:
        def draw(book: OpenWorkbook) -> _Drawn:
            wanted = _wanted(book, sheets)
            printed = print_sheets(book, wanted)
            papers = {sheet.setup.paper for sheet in printed}
            return _Drawn(
                export_pdf(book, wanted, book.path.stem),
                sum(len(sheet.layout.pages) for sheet in printed),
                book.path.stem,
                papers.pop() if len(papers) == 1 else None,
            )

        return self._desk.read(0, draw)


@dataclass(frozen=True, slots=True)
class _Drawn:
    """Un PDF entero. paper es el de todas sus páginas; None si hay varios."""

    raw: bytes
    pages: int
    title: str
    paper: int | None


def _wanted(book: OpenWorkbook, sheets: Sequence[int] | None) -> list[int]:
    """Las pedidas, en el orden de las pestañas. Una hoja de gráfico no tiene celdas."""
    known = book.info.sheets
    if sheets is None:
        sheets = [i for i, sheet in enumerate(known) if sheet.visibility is Visibility.VISIBLE]
    if any(not 0 <= index < len(known) for index in sheets):
        raise DeskError("El libro no tiene esa hoja.")
    return [index for index in sorted(set(sheets)) if known[index].has_cells]
