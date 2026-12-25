"""Exportar a PDF: las páginas de las hojas pedidas, con los mismos cortes que Excel."""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from app.cell_look import style_views
from app.cell_views import cell_views
from app.page_drawings import DrawingPainter
from app.page_headers import HeaderPainter, paint_headings
from app.page_painter import REACH, PanePainter, SheetLook, panes_of
from app.page_text import TextPainter
from app.workbooks import OpenWorkbook
from domain.printing.drawn_area import drawn_reach
from domain.printing.header_text import PageFacts
from domain.printing.letters import Letter
from domain.printing.page_setup import PageSetup, paper_dots
from domain.printing.paging import FULL_SCALE, Layout, Page, lay_out, scaled
from domain.printing.print_area import LineSizes, printed_lines, used_to_print
from domain.printing.printer_metrics import PrinterMetrics, letter_dots, printer_metrics
from domain.sheets.cells import Sheet
from domain.sheets.fonts import DEFAULT_FAMILY, DEFAULT_SIZE
from domain.sheets.references import MAX_COLUMN, Area
from services.ooxml.page_reader import read_page_setup
from services.printing.pdf_canvas import PdfCanvas


class PrintError(Exception):
    """No hay nada que imprimir, con el motivo para el usuario."""


@dataclass(frozen=True, slots=True)
class PrintedSheet:
    """Una hoja ya repartida en páginas."""

    index: int
    setup: PageSetup
    layout: Layout
    sizes: LineSizes


def print_sheets(book: OpenWorkbook, indexes: Sequence[int]) -> list[PrintedSheet]:
    """Las que tienen algo que imprimir, en el orden pedido."""
    found = (_printed(book, index) for index in indexes)
    return [sheet for sheet in found if sheet.layout.pages]


def export_pdf(
    book: OpenWorkbook,
    indexes: Sequence[int],
    title: str,
    now: datetime | None = None,
    only: int | None = None,
) -> bytes:
    """
    El PDF de esas hojas. now es la fecha que dicen los encabezados, y only, la única página que se
    dibuja, contando desde 1 entre todas; su número y el total siguen siendo los suyos.
    """
    sheets = print_sheets(book, indexes)
    if not sheets:
        raise PrintError("No hay nada que imprimir: la hoja está vacía.")
    canvas, moment = PdfCanvas(title), now or datetime.now()
    count, number, place = sum(len(sheet.layout.pages) for sheet in sheets), 0, 0
    if only is not None and not 1 <= only <= count:
        raise PrintError("Esa página ya no existe: el libro cambió.")
    folder = f"{book.path.parent}{os.sep}"
    for sheet in sheets:
        painter = _SheetPainter(book, sheet, canvas)
        name = book.info.sheets[sheet.index].name
        for position, page in enumerate(sheet.layout.pages):
            # La numeración sigue de una hoja a otra, salvo que la hoja diga por cuál empieza.
            is_first = position == 0 and sheet.setup.first_page is not None
            number = sheet.setup.first_page if is_first else number + 1
            place += 1
            if only is not None and only != place:
                continue
            facts = PageFacts(number, count, moment, name, book.path.name, folder)
            with canvas.page(*paper_dots(sheet.setup)):
                painter.paint(page, position, facts)
    return canvas.finish()


def _printed(book: OpenWorkbook, index: int) -> PrintedSheet:
    info = book.info
    sheet = book.sheet(index)
    setup = read_page_setup(book.current_package(), info.sheets[index].part, index)
    sizes = LineSizes(sheet, info.normal_font)
    drawn = drawn_reach(book.drawings(index), sizes, printer_metrics(info.normal_font))
    used = used_to_print(sheet, info.styles, info.normal_font, drawn)
    layout = lay_out(setup, printed_lines(setup, used, sizes), sizes.heads)
    return PrintedSheet(index, setup, layout, sizes)


class _SheetPainter:
    """Dibuja las páginas de una hoja."""

    def __init__(self, book: OpenWorkbook, printed: PrintedSheet, canvas: PdfCanvas) -> None:
        self._book, self._printed, self._canvas = book, printed, canvas
        self._sheet: Sheet = book.sheet(printed.index)
        self._metrics: PrinterMetrics = printer_metrics(book.info.normal_font)
        self._scale = printed.layout.scale
        self._styles = style_views(book.info)
        normal, share = book.info.normal_font, self._scale / FULL_SCALE
        self._texts = TextPainter(canvas, self._metrics, self._scale)
        self._headers = HeaderPainter(canvas, self._texts, printed.setup, normal, self._scale)
        self._drawings = DrawingPainter(
            canvas, self._metrics, book.part, share, printed.setup.is_black_and_white
        )

    def paint(self, page: Page, position: int, facts: PageFacts) -> None:
        """position es la de la página en su hoja, desde 0."""
        sizes, setup, share = self._printed.sizes, self._printed.setup, self._scale / FULL_SCALE
        self._headers.paint(position, facts)
        panes = panes_of(
            page,
            lambda row: scaled(sizes.row(row), self._scale),
            lambda column: scaled(sizes.column(column), self._scale),
        )
        for pane in panes:
            seen = pane.area
            # Un texto puede entrar desde columnas que no van en la página.
            left, right = max(seen.left - REACH, 1), min(seen.right + REACH, MAX_COLUMN)
            area = Area(seen.top, left, seen.bottom, right)
            met = self._book.met_rules(self._printed.index, area)
            merged = [item for item in self._sheet.merged_in(seen) if not area.contains(item)]
            cells = {}
            for part in (area, *(Area(m.top, m.left, m.top, m.left) for m in merged)):
                views = cell_views(self._book, self._sheet, part, met if part is area else {})
                cells |= {(view.row, view.column): view for view in views}
            look = SheetLook(
                self._sheet, self._styles, cells, setup.shows_grid, setup.is_black_and_white
            )
            PanePainter(self._canvas, self._texts, look, pane, share).paint()
        if not setup.is_draft:
            for pane in panes:
                self._drawings.paint(self._book.drawings(self._printed.index), pane)
        if setup.shows_headings:
            font = self._book.info.normal_font
            size = scaled(letter_dots(font.size or DEFAULT_SIZE), self._scale)
            letter = Letter(font.name or DEFAULT_FAMILY, size)
            paint_headings(self._canvas, panes, letter, page.heads, share)
