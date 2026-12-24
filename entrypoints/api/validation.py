"""Rutas de la validación de datos: escribir con aviso, y la lista y el mensaje de una celda."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from app.desk import WorkbookDesk
from app.validation_desk import ValidationDesk
from entrypoints.api.workbook import read_area


class WriteRequest(BaseModel):
    """accepted: ya se dijo que sí al aviso, o el texto se eligió de la lista."""

    cell: str
    text: str
    accepted: bool = False


def validation_router(desk: WorkbookDesk) -> APIRouter:
    router, rules = APIRouter(), ValidationDesk(desk)

    @router.post("/api/workbook/sheets/{index}/write")
    def write(index: int, body: WriteRequest) -> dict:
        """edited si quedó escrito; alert, si la regla de la celda no lo admite."""
        return asdict(rules.write(index, _spot(body.cell), body.text, accepted=body.accepted))

    @router.get("/api/workbook/sheets/{index}/validation")
    def cell_rule(index: int, cell: str) -> dict:
        view = rules.cell_view(index, _spot(cell))
        return {"rule": asdict(view) if view else None}

    @router.get("/api/workbook/sheets/{index}/validation/choices")
    def choices(index: int, cell: str) -> dict:
        return asdict(rules.choices(index, _spot(cell)))

    return router


def _spot(cell: str) -> tuple[int, int]:
    area = read_area(cell)
    return area.top, area.left
