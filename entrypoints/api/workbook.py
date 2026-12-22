"""Rutas del libro abierto: abrirlo, sus hojas, sus medidas y las celdas que se ven."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.desk import DeskError, WorkbookDesk
from app.workbooks import WorkbookFileError
from domain.sheets.references import Area


class OpenRequest(BaseModel):
    path: str


def workbook_router(desk: WorkbookDesk) -> APIRouter:
    """Las rutas son funciones normales: FastAPI las corre en hilos y ninguna frena a otra."""
    router = APIRouter()

    @router.get("/api/workbook")
    def current() -> dict:
        book = desk.current()
        return {
            "book": asdict(book) if book else None,
            "requested": str(desk.requested) if desk.requested else None,
        }

    @router.post("/api/workbook/open")
    def open_book(body: OpenRequest) -> dict:
        return asdict(desk.open(Path(body.path)))

    @router.post("/api/workbook/recalculate")
    def recalculate() -> dict:
        return {"sheets": desk.recalculate()}

    @router.get("/api/workbook/styles")
    def styles() -> dict:
        return {"styles": [asdict(style) for style in desk.styles()]}

    @router.get("/api/workbook/sheets/{index}")
    def layout(index: int) -> dict:
        return asdict(desk.layout(index))

    @router.get("/api/workbook/sheets/{index}/cells")
    def cells(index: int, area: str) -> dict:
        try:
            wanted = Area.parse(area)
        except ValueError as exc:
            raise DeskError("El rango pedido no es válido.") from exc
        return {"cells": [asdict(cell) for cell in desk.cells(index, wanted)]}

    return router


def add_error_answers(api: FastAPI) -> None:
    """Los errores que ya traen mensaje para la pantalla llegan a ella tal cual."""

    @api.exception_handler(WorkbookFileError)
    @api.exception_handler(DeskError)
    def explain(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)
