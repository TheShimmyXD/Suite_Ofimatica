"""Rutas de buscar y reemplazar en una hoja."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from app.desk import WorkbookDesk
from app.finding_desk import FindingDesk
from domain.sheets.finding import Search
from domain.sheets.references import Area
from entrypoints.api.workbook import read_area


class SearchRequest(BaseModel):
    """Con area se mira solo dentro de ella."""

    what: str
    whole: bool = False
    match_case: bool = False
    area: str | None = None

    def search(self) -> Search:
        return Search(self.what, self.whole, self.match_case)

    def inside(self) -> Area | None:
        return None if self.area is None else read_area(self.area)


class ListRequest(SearchRequest):
    """in_values busca en lo que se ve y no en la barra."""

    in_values: bool = False


class FindRequest(ListRequest):
    """La siguiente desde esa celda."""

    row: int
    column: int
    backwards: bool = False


class ReplaceRequest(SearchRequest):
    new: str


def finding_router(desk: WorkbookDesk) -> APIRouter:
    router, finder = APIRouter(), FindingDesk(desk)

    @router.post("/api/workbook/sheets/{index}/find")
    def find(index: int, body: FindRequest) -> dict:
        found = finder.find(
            index,
            body.search(),
            (body.row, body.column),
            backwards=body.backwards,
            in_values=body.in_values,
            area=body.inside(),
        )
        return asdict(found)

    @router.post("/api/workbook/sheets/{index}/find/all")
    def find_all(index: int, body: ListRequest) -> dict:
        found = finder.find_all(index, body.search(), in_values=body.in_values, area=body.inside())
        return asdict(found)

    @router.post("/api/workbook/sheets/{index}/replace")
    def replace(index: int, body: ReplaceRequest) -> dict:
        return asdict(finder.replace(index, body.search(), body.new, body.inside()))

    return router
