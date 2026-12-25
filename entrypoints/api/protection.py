"""La ruta que quita la protección de una hoja."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.desk import WorkbookDesk
from app.protection import unprotect
from entrypoints.api.workbook import read_area


class UnprotectRequest(BaseModel):
    """repr=False: la clave no debe salir en un registro si se anota el pedido."""

    password: str = Field(default="", repr=False)


def protection_router(desk: WorkbookDesk) -> APIRouter:
    router = APIRouter()

    @router.post("/api/workbook/sheets/{index}/unprotect")
    def remove(index: int, body: UnprotectRequest) -> dict:
        return asdict(desk.restructure(index, lambda book: unprotect(book, index, body.password)))

    @router.get("/api/workbook/sheets/{index}/free")
    def free(index: int, cell: str, down: int = 0, right: int = 0) -> dict:
        """A qué celda libre lleva una flecha o Tab en una hoja protegida."""
        spot = read_area(cell)
        start, book_rules = (spot.top, spot.left), desk.protection
        row, column = desk.read(
            index, lambda book: book_rules.step(book, index, start, down, right)
        )
        return {"row": row, "column": column}

    return router
