"""Rutas de ordenar y filtrar. Cada lista se nombra por una celda o un rango suyo."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.desk import WorkbookDesk
from app.list_desk import ListDesk
from domain.sheets.filtering import (
    AverageSide,
    ChosenValues,
    ColumnFilter,
    Comparison,
    Condition,
    Conditions,
    TopItems,
)
from domain.sheets.sorting import SortKey
from entrypoints.api.workbook import read_area

# Las que ofrece el cuadro de Excel.
MAX_KEYS = 64


class ListRequest(BaseModel):
    area: str


class ButtonRequest(ListRequest):
    """Un botón de ordenar, con la celda activa y la respuesta a si se ordena la lista entera."""

    row: int
    column: int
    descends: bool = False
    widens: bool | None = None


class KeyRequest(BaseModel):
    column: int
    descends: bool = False


class SortRequest(ListRequest):
    keys: list[KeyRequest] = Field(min_length=1, max_length=MAX_KEYS)
    has_heading: bool
    exact: bool = False


class ValuesRequest(BaseModel):
    """Lo marcado en la lista de valores."""

    texts: list[str] = []
    has_blanks: bool = False
    dates: list[list[int]] = []


class ConditionRequest(BaseModel):
    comparison: Comparison
    text: str


class TopRequest(BaseModel):
    count: float = Field(gt=0, le=500)
    is_top: bool = True
    is_percent: bool = False


class FilterRequest(ListRequest):
    """Lo que filtra una columna: uno solo de estos. Sin ninguno, deja de filtrar."""

    column: int
    values: ValuesRequest | None = None
    conditions: list[ConditionRequest] = Field(default=[], max_length=2)
    needs_all: bool = False
    top: TopRequest | None = None
    above_average: bool | None = None

    def rule(self) -> ColumnFilter | None:
        if self.values is not None:
            dates = tuple(map(tuple, self.values.dates))
            return ChosenValues(tuple(self.values.texts), self.values.has_blanks, dates)
        if self.conditions:
            tests = tuple(Condition(test.comparison, test.text) for test in self.conditions)
            return Conditions(tests, self.needs_all)
        if self.top is not None:
            return TopItems(self.top.count, self.top.is_top, self.top.is_percent)
        if self.above_average is not None:
            return AverageSide(self.above_average)
        return None


def lists_router(desk: WorkbookDesk) -> APIRouter:
    router, lists = APIRouter(prefix="/api/workbook/sheets/{index}"), ListDesk(desk)

    @router.get("/list")
    def list_at(index: int, area: str) -> dict:
        return asdict(lists.list_at(index, read_area(area)))

    @router.post("/sort")
    def sort(index: int, body: SortRequest) -> dict:
        keys = [SortKey(key.column, key.descends) for key in body.keys]
        area = read_area(body.area)
        done = lists.sort(index, area, keys, has_heading=body.has_heading, exact=body.exact)
        return asdict(done)

    @router.post("/sort/cell")
    def sort_by_cell(index: int, body: ButtonRequest) -> dict:
        done = lists.sort_by_cell(
            index,
            read_area(body.area),
            (body.row, body.column),
            descends=body.descends,
            widens=body.widens,
        )
        return asdict(done)

    @router.get("/filter")
    def column_values(index: int, area: str, column: int) -> dict:
        """Lo que muestra la flecha de esa columna."""
        return asdict(lists.column_values(index, read_area(area), column))

    @router.post("/filter")
    def filter_column(index: int, body: FilterRequest) -> dict:
        return asdict(lists.filter_column(index, read_area(body.area), body.column, body.rule()))

    @router.post("/filter/toggle")
    def toggle(index: int, body: ListRequest) -> dict:
        return asdict(lists.toggle_filter(index, read_area(body.area)))

    @router.post("/filter/clear")
    def clear(index: int, body: ListRequest) -> dict:
        return asdict(lists.clear_filters(index, read_area(body.area)))

    @router.post("/filter/reapply")
    def reapply(index: int, body: ListRequest) -> dict:
        return asdict(lists.reapply_filter(index, read_area(body.area)))

    return router
