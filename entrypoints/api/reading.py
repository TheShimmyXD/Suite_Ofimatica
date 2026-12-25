"""Las rutas con que la ventana pinta un libro: sus estilos, sus hojas, sus celdas e imágenes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, replace

from fastapi import APIRouter, Response

from app.desk import DeskError, WorkbookDesk
from domain.sheets.references import Area


def read_area(text: str) -> Area:
    try:
        return Area.parse(text)
    except ValueError as exc:
        raise DeskError("El rango pedido no es válido.") from exc


def add_reading_routes(router: APIRouter, base: str, desk_of: Callable[[], WorkbookDesk]) -> None:
    """desk_of da el libro de esas rutas en el momento del pedido."""

    @router.get(f"{base}/styles")
    def styles() -> dict:
        return {"styles": [asdict(style) for style in desk_of().styles()]}

    @router.get(f"{base}/images")
    def image(part: str) -> Response:
        data, kind = desk_of().image(part)
        return Response(data, media_type=kind)

    @router.get(f"{base}/sheets/{{index}}")
    def layout(index: int) -> dict:
        return asdict(desk_of().layout(index))

    @router.get(f"{base}/sheets/{{index}}/cells")
    def cells(index: int, area: str) -> dict:
        """look es el sitio de su estilo en looks: así no viaja repetido en cada celda."""
        cells, places = desk_of().cells(index, read_area(area)), {}
        for cell in cells:
            if cell.look is not None:
                places.setdefault(cell.look, len(places))
        return {
            "cells": [
                asdict(replace(cell, look=None)) | {"look": places.get(cell.look)} for cell in cells
            ],
            "looks": [asdict(look) for look in places],
        }
