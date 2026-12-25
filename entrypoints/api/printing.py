"""Rutas para imprimir: los ajustes de página, el número de páginas y el PDF."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from app.desk import WorkbookDesk
from app.printing_desk import PrintingDesk
from domain.printing.page_setup import Margins, PageSettings


class PagesRequest(BaseModel):
    """Sin sheets, todas las hojas a la vista."""

    sheets: list[int] | None = None


class PdfRequest(PagesRequest):
    path: str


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

    @router.get("/api/printing/sheets/{index}/settings")
    def settings(index: int) -> dict:
        return asdict(desk.read(index, lambda book: book.page_settings(index)))

    @router.put("/api/printing/sheets/{index}/settings")
    def set_settings(index: int, body: SettingsRequest) -> dict:
        return asdict(desk.change(index, lambda book: book.set_page(index, body.settings())))

    @router.post("/api/printing/pdf")
    def pdf(body: PdfRequest) -> dict:
        return asdict(printing.export(Path(body.path), body.sheets))

    return router
