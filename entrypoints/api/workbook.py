"""Rutas del libro abierto: sus hojas, sus medidas y las celdas que se ven."""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Literal

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from app.desk import DeskError, Spot, WorkbookDesk
from app.validation_desk import ValidationDesk
from app.workbooks import EditError, WorkbookFileError
from domain.sheets.formatting import BorderChange, Edge, FormatChange
from domain.sheets.merging import Merge
from domain.sheets.references import Area
from domain.sheets.shifting import Shift


class CellRequest(BaseModel):
    """accepted: ya se dijo que sí al aviso de su validación."""

    row: int
    column: int
    text: str
    accepted: bool = False


class AreaRequest(BaseModel):
    area: str


class SumRequest(BaseModel):
    """cell es la celda activa."""

    area: str
    cell: str


class MergeRequest(BaseModel):
    area: str
    kind: Merge


class LinesRequest(BaseModel):
    """count filas o columnas que entran antes de first, o que se borran desde first."""

    first: int
    count: int
    by_columns: bool = False
    deletes: bool = False


class NameRequest(BaseModel):
    name: str


class PlaceRequest(BaseModel):
    """before es la hoja que queda después; una más que la última la pone al final."""

    before: int


class VisibleRequest(BaseModel):
    visible: bool


class TabColorRequest(BaseModel):
    """RRGGBB, o None para quitarlo."""

    color: str | None


class DecimalsRequest(BaseModel):
    """cell es la celda activa: la que dice de qué formato se parte."""

    area: str
    cell: str
    step: Literal[1, -1]


class BorderRequest(BaseModel):
    edges: list[Edge]
    line: str | None = "thin"
    color: str | None = None


class FormatRequest(BaseModel):
    """Lo que no viene no se cambia."""

    area: str
    font: str | None = None
    size: float | None = None
    bold: bool | None = None
    italic: bool | None = None
    strike: bool | None = None
    underline: bool | None = None
    color: str | None = None
    fill: str | None = None
    horizontal: str | None = None
    vertical: str | None = None
    indent: int = 0
    wrap: bool | None = None
    number_format: str | None = None
    borders: BorderRequest | None = None

    def change(self) -> FormatChange:
        borders = self.borders
        return FormatChange(
            **self.model_dump(exclude={"area", "borders"}),
            borders=borders and BorderChange(frozenset(borders.edges), borders.line, borders.color),
        )


def workbook_router(desk: WorkbookDesk) -> APIRouter:
    """Las rutas son funciones normales: FastAPI las corre en hilos y ninguna frena a otra."""
    router, rules = APIRouter(), ValidationDesk(desk)

    @router.get("/api/workbook")
    def current() -> dict:
        book = desk.current()
        return {
            "book": asdict(book) if book else None,
            "requested": str(desk.requested) if desk.requested else None,
        }

    @router.post("/api/workbook/recalculate")
    def recalculate() -> dict:
        return {"sheets": desk.recalculate()}

    @router.get("/api/workbook/styles")
    def styles() -> dict:
        return {"styles": [asdict(style) for style in desk.styles()]}

    @router.get("/api/workbook/format-choices")
    def format_choices() -> dict:
        return asdict(desk.format_choices())

    @router.get("/api/workbook/helps")
    def helps() -> dict:
        return asdict(desk.helps())

    @router.get("/api/workbook/sheets/{index}")
    def layout(index: int) -> dict:
        return asdict(desk.layout(index))

    @router.get("/api/workbook/images")
    def image(part: str) -> Response:
        data, kind = desk.image(part)
        return Response(data, media_type=kind)

    @router.get("/api/workbook/sheets/{index}/cells")
    def cells(index: int, area: str) -> dict:
        """look es el sitio de su estilo en looks: así no viaja repetido en cada celda."""
        cells, places = desk.cells(index, read_area(area)), {}
        for cell in cells:
            if cell.look is not None:
                places.setdefault(cell.look, len(places))
        return {
            "cells": [
                asdict(replace(cell, look=None)) | {"look": places.get(cell.look)} for cell in cells
            ],
            "looks": [asdict(look) for look in places],
        }

    @router.get("/api/workbook/sheets/{index}/entry")
    def entry(index: int, cell: str) -> dict:
        """Lo que tiene la celda, y su validación si hay algo que mostrar."""
        spot = read_area(cell)
        rule = rules.cell_view(index, (spot.top, spot.left))
        found = asdict(desk.entry(index, spot.top, spot.left))
        return {**found, "rule": asdict(rule) if rule else None}

    @router.get("/api/workbook/sheets/{index}/edge")
    def edge(index: int, cell: str, down: int = 0, right: int = 0) -> dict:
        spot = read_area(cell)
        return asdict(desk.edge(index, spot.top, spot.left, down, right))

    @router.get("/api/workbook/sheets/{index}/summary")
    def summary(index: int, area: str, cell: str) -> dict:
        active = read_area(cell)
        return asdict(desk.summary(index, read_area(area), Spot(active.top, active.left)))

    @router.get("/api/workbook/sheets/{index}/find")
    def find(index: int, text: str) -> dict:
        return asdict(desk.find(index, text))

    @router.post("/api/workbook/sheets/{index}/edit")
    def edit(index: int, body: CellRequest) -> Response:
        """Con 409, la validación de la celda no lo admite: alert es lo que hay que preguntar."""
        spot = body.row, body.column
        written = rules.write(index, spot, body.text, accepted=body.accepted)
        if written.alert is not None:
            refused = {"detail": written.alert.text, "alert": asdict(written.alert)}
            return JSONResponse(refused, status_code=409)
        return JSONResponse(asdict(written.edited))

    @router.post("/api/workbook/sheets/{index}/sum")
    def auto_sum(index: int, body: SumRequest) -> dict:
        cell = read_area(body.cell)
        return asdict(desk.auto_sum(index, read_area(body.area), Spot(cell.top, cell.left)))

    @router.post("/api/workbook/sheets/{index}/clear")
    def clear(index: int, body: AreaRequest) -> dict:
        return asdict(desk.clear(index, read_area(body.area)))

    @router.post("/api/workbook/sheets/{index}/format")
    def format_cells(index: int, body: FormatRequest) -> dict:
        return asdict(desk.format(index, read_area(body.area), body.change()))

    @router.post("/api/workbook/sheets/{index}/decimals")
    def change_decimals(index: int, body: DecimalsRequest) -> dict:
        cell = read_area(body.cell)
        active = Spot(cell.top, cell.left)
        return asdict(desk.change_decimals(index, read_area(body.area), active, body.step))

    @router.post("/api/workbook/sheets/{index}/merge")
    def merge_cells(index: int, body: MergeRequest) -> dict:
        return asdict(desk.merge(index, read_area(body.area), body.kind))

    @router.post("/api/workbook/sheets/{index}/lines")
    def change_lines(index: int, body: LinesRequest) -> dict:
        return asdict(desk.change_lines(index, Shift(**body.model_dump())))

    @router.post("/api/workbook/sheets/{index}/add")
    def add_sheet(index: int) -> dict:
        return asdict(desk.add_sheet(index))

    @router.post("/api/workbook/sheets/{index}/remove")
    def remove_sheet(index: int) -> dict:
        return asdict(desk.remove_sheet(index))

    @router.post("/api/workbook/sheets/{index}/name")
    def rename_sheet(index: int, body: NameRequest) -> dict:
        return asdict(desk.rename_sheet(index, body.name))

    @router.post("/api/workbook/sheets/{index}/move")
    def move_sheet(index: int, body: PlaceRequest) -> dict:
        return asdict(desk.move_sheet(index, body.before))

    @router.post("/api/workbook/sheets/{index}/copy")
    def copy_sheet(index: int) -> dict:
        return asdict(desk.copy_sheet(index))

    @router.post("/api/workbook/sheets/{index}/visible")
    def show_sheet(index: int, body: VisibleRequest) -> dict:
        return asdict(desk.show_sheet(index, body.visible))

    @router.post("/api/workbook/sheets/{index}/tab-color")
    def paint_tab(index: int, body: TabColorRequest) -> dict:
        return asdict(desk.paint_tab(index, body.color))

    @router.post("/api/workbook/undo")
    def undo() -> dict:
        return asdict(desk.undo())

    @router.post("/api/workbook/redo")
    def redo() -> dict:
        return asdict(desk.redo())

    @router.post("/api/workbook/save")
    def save() -> dict:
        return asdict(desk.save())

    return router


def read_area(text: str) -> Area:
    try:
        return Area.parse(text)
    except ValueError as exc:
        raise DeskError("El rango pedido no es válido.") from exc


def add_error_answers(api: FastAPI) -> None:
    """Los errores que ya traen mensaje para la pantalla llegan a ella tal cual."""

    @api.exception_handler(WorkbookFileError)
    @api.exception_handler(DeskError)
    @api.exception_handler(EditError)
    def explain(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)
