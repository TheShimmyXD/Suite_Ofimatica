"""Rutas para imprimir: el número de páginas y el PDF."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from app.desk import WorkbookDesk
from app.printing_desk import PrintingDesk


class PagesRequest(BaseModel):
    """Sin sheets, todas las hojas a la vista."""

    sheets: list[int] | None = None


class PdfRequest(PagesRequest):
    path: str


def printing_router(desk: WorkbookDesk) -> APIRouter:
    router, printing = APIRouter(), PrintingDesk(desk)

    @router.post("/api/printing/pages")
    def pages(body: PagesRequest) -> dict:
        return {"sheets": [asdict(view) for view in printing.pages(body.sheets)]}

    @router.post("/api/printing/pdf")
    def pdf(body: PdfRequest) -> dict:
        return asdict(printing.export(Path(body.path), body.sheets))

    return router
