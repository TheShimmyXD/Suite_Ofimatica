"""Quitar la protección de una hoja, y cómo se responde a lo que ella no deja hacer."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.desk import WorkbookDesk
from app.protection import ProtectedSheetError, unprotect


class UnprotectRequest(BaseModel):
    """repr=False: la clave no debe salir en un registro si se anota el pedido."""

    password: str = Field(default="", repr=False)


def protection_router(desk: WorkbookDesk) -> APIRouter:
    router = APIRouter()

    @router.post("/api/workbook/sheets/{index}/unprotect")
    def remove(index: int, body: UnprotectRequest) -> dict:
        return asdict(desk.restructure(index, lambda book: unprotect(book, index, body.password)))

    return router


def add_protection_answer(api: FastAPI) -> None:
    """Con un código propio, la ventana lo dice en un aviso y no como un error."""

    @api.exception_handler(ProtectedSheetError)
    def explain(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=423)
