"""Rutas para comparar el libro abierto con otra versión y para pintarla."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from app.comparison_desk import ComparisonDesk
from app.desk import WorkbookDesk
from entrypoints.api.reading import add_reading_routes


class PathRequest(BaseModel):
    path: str


def comparing_router(desk: WorkbookDesk) -> APIRouter:
    """La otra versión se lee con las mismas rutas que el libro abierto, en /api/comparison."""
    router, comparison = APIRouter(), ComparisonDesk(desk)

    @router.post("/api/comparison/backup")
    def with_backup() -> dict:
        return asdict(comparison.with_backup())

    @router.post("/api/comparison/file")
    def with_file(body: PathRequest) -> dict:
        return asdict(comparison.with_file(Path(body.path)))

    @router.post("/api/comparison/close")
    def close() -> dict:
        comparison.close()
        return {}

    add_reading_routes(router, "/api/comparison", lambda: comparison.other)
    return router
