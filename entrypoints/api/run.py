"""
Arranque de la API local, sobre ``jacck_common.webapi``: token, puerto al azar que lee la
ventana y apagado cuando ella se cierra.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from jacck_common.webapi.names import SidecarNames
from jacck_common.webapi.security import allowed_origins
from jacck_common.webapi.serve import serve, session_token
from jacck_common.webapi.server import create_base_api

from app.desk import WorkbookDesk
from app.file_desk import FileDesk
from entrypoints.api.annotations import annotations_router
from entrypoints.api.clipboard import clipboard_router
from entrypoints.api.comparing import comparing_router
from entrypoints.api.files import files_router
from entrypoints.api.finding import finding_router
from entrypoints.api.line_sizes import line_sizes_router
from entrypoints.api.lists import lists_router
from entrypoints.api.printing import printing_router
from entrypoints.api.protection import add_protection_answer, protection_router
from entrypoints.api.validation import validation_router
from entrypoints.api.workbook import add_error_answers, workbook_router
from paths import API_SESSION_JSON, user_data_dir

# El mismo prefijo que usa la ventana en desktop/src-tauri/src/main.rs.
NAMES = SidecarNames("SUITE")
# El de web/vite.config.ts.
VITE_PORT = 5175


def create_api(
    token: str, desk: WorkbookDesk, version: str = "", files: FileDesk | None = None
) -> FastAPI:
    """Sin files, la ventana abre y guarda igual, pero no recuerda nada entre sesiones."""
    api = create_base_api(
        title="Suite Ofimática",
        token=token,
        allowed_origins=allowed_origins(VITE_PORT),
        health=lambda: {"version": version},
    )
    api.include_router(workbook_router(desk))
    api.include_router(annotations_router(desk))
    api.include_router(clipboard_router(desk))
    api.include_router(comparing_router(desk))
    api.include_router(line_sizes_router(desk))
    api.include_router(lists_router(desk))
    api.include_router(finding_router(desk))
    api.include_router(validation_router(desk))
    api.include_router(protection_router(desk))
    api.include_router(printing_router(desk))
    api.include_router(files_router(desk, files or FileDesk(desk)))
    add_error_answers(api)
    add_protection_answer(api)
    return api


def run_api(requested: Path | None, version: str) -> int:
    """Corre hasta que la ventana cierre la entrada estándar, o hasta Ctrl+C."""
    token = session_token(NAMES)
    desk = WorkbookDesk(requested)
    files = FileDesk(desk, user_data_dir())
    api = create_api(token, desk, version, files)
    try:
        return serve(api, names=NAMES, token=token, session_path=API_SESSION_JSON)
    finally:
        # Si la ventana murió con algo sin guardar, su copia queda para la próxima vez.
        files.close()
