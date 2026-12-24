"""Rutas de copiar, cortar, pegar y rellenar."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from app.clipboard import ClipboardDesk
from app.desk import WorkbookDesk
from app.pasting import Paste
from domain.sheets.filling import FillKind
from domain.sheets.pasting import PasteKind
from entrypoints.api.workbook import read_area


class PasteRequest(BaseModel):
    """Lo copiado (source, en la hoja sheet) y dónde se pega (area). turns es trasponer; is_brush, copiar formato."""

    sheet: int
    source: str
    area: str
    kind: PasteKind = PasteKind.ALL
    turns: bool = False
    is_brush: bool = False


class CutRequest(BaseModel):
    """Lo cortado (source, en la hoja sheet) y a dónde va (area)."""

    sheet: int
    source: str
    area: str


class FillRequest(BaseModel):
    """source es lo elegido y area, hasta dónde se arrastró, contándolo."""

    source: str
    area: str
    kind: FillKind = FillKind.NORMAL


class BelowRequest(BaseModel):
    source: str


class ShrinkRequest(BaseModel):
    """source es lo elegido y area, lo que queda; si es lo mismo, se borra todo."""

    source: str
    area: str


class RepeatRequest(BaseModel):
    """is_down es Ctrl+D; sin él, Ctrl+J."""

    area: str
    is_down: bool


class TextRequest(BaseModel):
    area: str
    text: str


def clipboard_router(desk: WorkbookDesk) -> APIRouter:
    router, clipboard = APIRouter(), ClipboardDesk(desk)

    @router.get("/api/workbook/sheets/{index}/text")
    def text(index: int, area: str) -> dict:
        return {"text": clipboard.text(index, read_area(area))}

    @router.post("/api/workbook/sheets/{index}/paste")
    def paste(index: int, body: PasteRequest) -> dict:
        copied = Paste(body.sheet, read_area(body.source), body.kind, body.turns, body.is_brush)
        return asdict(clipboard.paste(index, read_area(body.area), copied))

    @router.post("/api/workbook/sheets/{index}/cut")
    def cut(index: int, body: CutRequest) -> dict:
        source, target = read_area(body.source), read_area(body.area)
        return asdict(clipboard.cut(body.sheet, source, index, target))

    @router.post("/api/workbook/sheets/{index}/fill")
    def fill(index: int, body: FillRequest) -> dict:
        source, target = read_area(body.source), read_area(body.area)
        return asdict(clipboard.fill(index, source, target, body.kind))

    @router.post("/api/workbook/sheets/{index}/fill-below")
    def fill_below(index: int, body: BelowRequest) -> dict:
        return asdict(clipboard.fill_below(index, read_area(body.source)))

    @router.post("/api/workbook/sheets/{index}/shrink")
    def shrink(index: int, body: ShrinkRequest) -> dict:
        source, kept = read_area(body.source), read_area(body.area)
        return asdict(clipboard.shrink(index, source, kept))

    @router.post("/api/workbook/sheets/{index}/repeat")
    def repeat(index: int, body: RepeatRequest) -> dict:
        return asdict(clipboard.repeat(index, read_area(body.area), is_down=body.is_down))

    @router.post("/api/workbook/sheets/{index}/paste-text")
    def paste_text(index: int, body: TextRequest) -> dict:
        return asdict(clipboard.paste_text(index, read_area(body.area), body.text))

    return router
