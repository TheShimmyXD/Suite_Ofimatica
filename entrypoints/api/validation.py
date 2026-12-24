"""La lista desplegable de una celda. Escribir con aviso va con las demás ediciones."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from app.desk import WorkbookDesk
from app.validation_desk import ValidationDesk
from entrypoints.api.workbook import read_area


class PickRequest(BaseModel):
    """Un elemento de la lista de esa celda, como se ve en ella."""

    row: int
    column: int
    item: str


def validation_router(desk: WorkbookDesk) -> APIRouter:
    router, rules = APIRouter(), ValidationDesk(desk)

    @router.get("/api/workbook/sheets/{index}/choices")
    def choices(index: int, cell: str) -> dict:
        spot = read_area(cell)
        return asdict(rules.choices(index, (spot.top, spot.left)))

    @router.post("/api/workbook/sheets/{index}/choices")
    def pick(index: int, body: PickRequest) -> dict:
        return asdict(rules.pick(index, (body.row, body.column), body.item))

    return router
