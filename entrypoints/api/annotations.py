"""Rutas de las notas y los enlaces de una hoja."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from app.desk import Spot, WorkbookDesk
from entrypoints.api.workbook import AreaRequest, read_area


class NoteRequest(BaseModel):
    cell: str
    text: str


class LinkRequest(BaseModel):
    """address es la dirección que se le mostró a quien aceptó abrirla."""

    cell: str
    address: str


def annotations_router(desk: WorkbookDesk) -> APIRouter:
    router = APIRouter()

    @router.get("/api/workbook/sheets/{index}/annotations")
    def annotations(index: int) -> dict:
        return asdict(desk.annotations(index))

    @router.post("/api/workbook/sheets/{index}/notes")
    def write_note(index: int, body: NoteRequest) -> dict:
        return asdict(desk.write_note(index, _spot(body.cell), body.text))

    @router.post("/api/workbook/sheets/{index}/notes/remove")
    def remove_notes(index: int, body: AreaRequest) -> dict:
        return asdict(desk.remove_notes(index, read_area(body.area)))

    @router.post("/api/workbook/sheets/{index}/links/open")
    def open_link(index: int, body: LinkRequest) -> dict:
        desk.open_link(index, _spot(body.cell), body.address)
        return {}

    return router


def _spot(cell: str) -> Spot:
    area = read_area(cell)
    return Spot(area.top, area.left)
