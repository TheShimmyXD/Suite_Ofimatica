"""Rutas de archivo: libro nuevo, abrir, guardar como, recientes, recuperación y respaldo."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from app.desk import WorkbookDesk
from app.file_desk import FileDesk


class PathRequest(BaseModel):
    path: str


class LostRequest(BaseModel):
    key: str


class SheetRequest(BaseModel):
    sheet: int


def files_router(desk: WorkbookDesk, files: FileDesk) -> APIRouter:
    router = APIRouter()

    @router.get("/api/files")
    def known_files() -> dict:
        return asdict(files.files())

    @router.post("/api/workbook/new")
    def new_book() -> dict:
        return asdict(files.new())

    @router.post("/api/workbook/open")
    def open_book(body: PathRequest) -> dict:
        return asdict(files.open(Path(body.path)))

    @router.post("/api/workbook/save-as")
    def save_as(body: PathRequest) -> dict:
        return asdict(files.save_as(Path(body.path)))

    @router.post("/api/files/recover")
    def recover(body: LostRequest) -> dict:
        return asdict(files.recover(body.key))

    @router.post("/api/files/discard")
    def discard_lost(body: LostRequest) -> dict:
        files.discard_lost(body.key)
        return asdict(files.files())

    @router.post("/api/workbook/discard-changes")
    def discard_changes() -> dict:
        files.discard_changes()
        return {}

    @router.get("/api/workbook/backup")
    def backup() -> dict:
        found = desk.backup()
        return {"backup": asdict(found) if found else None}

    @router.post("/api/workbook/backup/restore")
    def restore_backup(body: SheetRequest) -> dict:
        return asdict(desk.restore_backup(body.sheet))

    return router
