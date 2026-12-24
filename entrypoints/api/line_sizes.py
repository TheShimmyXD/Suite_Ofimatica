"""Rutas del ancho, el alto y la visibilidad de filas y columnas enteras."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from app.desk import WorkbookDesk
from app.line_sizes import LineSize, shown_size
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area


class SizeRequest(BaseModel):
    """Las filas (of_rows) o columnas de first a last, y una sola medida (LineSize)."""

    first: int
    last: int
    of_rows: bool = False
    pixels: int | None = None
    typed: float | None = None
    fits: bool = False
    hidden: bool | None = None
    hides_next: int = 0


def lines_area(first: int, last: int, of_rows: bool) -> Area:
    first, last = min(first, last), max(first, last)
    return Area(first, 1, last, MAX_COLUMN) if of_rows else Area(1, first, MAX_ROW, last)


def line_sizes_router(desk: WorkbookDesk) -> APIRouter:
    router = APIRouter()

    @router.post("/api/workbook/sheets/{index}/sizes")
    def resize(index: int, body: SizeRequest) -> dict:
        size = LineSize(
            body.pixels, body.typed, body.fits, body.hidden, body.of_rows, body.hides_next
        )
        area = lines_area(body.first, body.last, body.of_rows)
        return asdict(desk.change(index, lambda book: book.resize_lines(index, area, size)))

    @router.get("/api/workbook/sheets/{index}/sizes")
    def size(index: int, line: int, of_rows: bool = False) -> dict:
        """Lo que el diálogo de ancho o de alto muestra al abrirse: caracteres o puntos."""
        return {"size": desk.read(index, lambda book: shown_size(book, index, line, of_rows))}

    return router
