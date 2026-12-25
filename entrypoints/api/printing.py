"""Rutas para imprimir: los ajustes de página, la vista previa, el PDF y la impresora."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.desk import WorkbookDesk
from app.printing_desk import PrintingDesk
from domain.printing.page_setup import Margins, PageSettings


class PagesRequest(BaseModel):
    """Sin sheets, todas las hojas a la vista."""

    sheets: list[int] | None = None


class PreviewRequest(PagesRequest):
    """page cuenta desde 1 entre las páginas de todas las hojas."""

    page: int


class PdfRequest(PagesRequest):
    path: str


class PrintRequest(PagesRequest):
    printer: str
    copies: int = 1


class MarginsRequest(BaseModel):
    """En pulgadas."""

    left: float
    right: float
    top: float
    bottom: float
    header: float
    footer: float


class SettingsRequest(BaseModel):
    """Los de una hoja, enteros. fit son páginas de ancho y de alto; 0, las que hagan falta."""

    paper: int
    is_landscape: bool
    scale: int
    fit: tuple[int, int] | None = None
    margins: MarginsRequest

    def settings(self) -> PageSettings:
        margins = Margins(**self.margins.model_dump())
        return PageSettings(self.paper, self.is_landscape, self.scale, self.fit, margins)


def printing_router(desk: WorkbookDesk) -> APIRouter:
    router, printing = APIRouter(), PrintingDesk(desk)

    @router.post("/api/printing/pages")
    def pages(body: PagesRequest) -> dict:
        return {"sheets": [asdict(view) for view in printing.pages(body.sheets)]}

    @router.post("/api/printing/preview")
    def preview(body: PreviewRequest) -> Response:
        """Una página, en PDF."""
        return Response(printing.preview(body.page, body.sheets), media_type="application/pdf")

    @router.get("/api/printing/printers")
    def printers() -> dict:
        return {"printers": [asdict(printer) for printer in printing.printers()]}

    @router.post("/api/printing/print")
    def print_(body: PrintRequest) -> dict:
        return asdict(printing.send(body.printer, body.copies, body.sheets))

    @router.get("/api/printing/sheets/{index}/settings")
    def settings(index: int) -> dict:
        return asdict(desk.read(index, lambda book: book.page_settings(index)))

    @router.post("/api/printing/sheets/{index}/settings")
    def set_settings(index: int, body: SettingsRequest) -> dict:
        return asdict(desk.change(index, lambda book: book.set_page(index, body.settings())))

    @router.post("/api/printing/pdf")
    def pdf(body: PdfRequest) -> dict:
        return asdict(printing.export(Path(body.path), body.sheets))

    return router
