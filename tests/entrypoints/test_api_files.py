"""Rutas de archivo, y la recuperación de punta a punta con el proceso muerto de verdad."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from app.file_desk import FileDesk
from entrypoints.api.run import NAMES, create_api
from paths import FIXTURES_DIR, ROOT

ORIGIN = "tauri://localhost"
HEADERS = {"Authorization": "Bearer secret", "Origin": ORIGIN}


@pytest.fixture
def book(tmp_path) -> Path:
    return shutil.copyfile(FIXTURES_DIR / "cells.xlsx", tmp_path / "libro.xlsx")


@contextmanager
def window(folder: Path):
    """La API sola, sin la ventana: un pedido es call(ruta, cuerpo)."""
    environ = {
        **os.environ,
        NAMES.watch_stdin_env: "1",
        NAMES.token_env: "secret",
        "XDG_DATA_HOME": str(folder),
        "LOCALAPPDATA": str(folder),
    }
    process = subprocess.Popen(
        [sys.executable, "main.py", "api"],
        cwd=ROOT,
        env=environ,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )

    def call(route: str, body: dict | None = None) -> dict:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}{route}",
            data=None if body is None else json.dumps(body).encode(),
            headers={**HEADERS, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10) as answer:
            return json.load(answer)

    try:
        port = int(process.stdout.readline().removeprefix(NAMES.port_prefix))
        yield process, call
    finally:
        process.kill()
        process.wait()
        process.stdin.close()
        process.stdout.close()


def test_killed_process_offers_what_was_typed(tmp_path, book):
    before = book.read_bytes()
    with window(tmp_path) as (process, call):
        call("/api/workbook/open", {"path": str(book)})
        for row in range(9, 12):
            call("/api/workbook/sheets/0/edit", {"row": row, "column": 1, "text": f"fila {row}"})
        # Más que la pausa de la copia: lo tecleado en el último instante sí se pierde.
        time.sleep(1.0)
        process.kill()
        process.wait()
    assert book.read_bytes() == before
    with window(tmp_path) as (_, call):
        (lost,) = call("/api/files")["lost"]
        assert lost["name"] == "libro.xlsx"
        assert call("/api/files/recover", {"key": lost["key"]})["state"]["unsaved"]
        cells = call("/api/workbook/sheets/0/cells?area=A9:A11")["cells"]
        assert [cell["text"] for cell in cells] == ["fila 9", "fila 10", "fila 11"]
        assert call("/api/files")["lost"] == []
        assert book.read_bytes() == before


def test_window_that_vanishes_loses_nothing(tmp_path, book):
    """Si muere la ventana y no la API, ella alcanza a copiar hasta el último cambio."""
    with window(tmp_path) as (process, call):
        call("/api/workbook/open", {"path": str(book)})
        call("/api/workbook/sheets/0/edit", {"row": 9, "column": 1, "text": "último"})
        process.stdin.close()
        assert process.wait(timeout=10) == 0
    with window(tmp_path) as (_, call):
        (lost,) = call("/api/files")["lost"]
        call("/api/files/recover", {"key": lost["key"]})
        cells = call("/api/workbook/sheets/0/cells?area=A9:A9")["cells"]
        assert cells[0]["text"] == "último"


def test_save_as_backup_and_discard(tmp_path, book):
    desk = WorkbookDesk()
    files = FileDesk(desk, tmp_path / "datos")
    client = TestClient(
        create_api("secret", desk, files=files), base_url="http://127.0.0.1", headers=HEADERS
    )
    client.post("/api/workbook/open", json={"path": str(book)})
    assert client.get("/api/workbook/backup").json() == {"backup": None}
    target = tmp_path / "otro.xlsx"
    saved = client.post("/api/workbook/save-as", json={"path": str(target)}).json()
    assert (saved["name"], saved["path"]) == ("otro.xlsx", str(target))
    refused = client.post("/api/workbook/save-as", json={"path": str(tmp_path / "a.xlsm")})
    assert (refused.status_code, "macros" in refused.json()["detail"]) == (400, True)
    client.post("/api/workbook/sheets/0/edit", json={"row": 9, "column": 1, "text": "x"})
    client.post("/api/workbook/save")
    assert client.get("/api/workbook/backup").json()["backup"]["name"] == "otro.respaldo.xlsx"
    restored = client.post("/api/workbook/backup/restore", json={"sheet": 0}).json()
    assert restored["state"]["unsaved"] and restored["book"]["name"] == "otro.xlsx"
    assert client.post("/api/workbook/discard-changes").json() == {}
    files.close()
    listed = client.get("/api/files").json()
    assert [item["name"] for item in listed["recent"]] == ["otro.xlsx", "libro.xlsx"]
    assert listed["lost"] == []
    gone = client.post("/api/files/discard", json={"key": "sesion-no"})
    assert gone.status_code == 400


def test_new_book(tmp_path):
    desk = WorkbookDesk()
    files = FileDesk(desk, tmp_path / "datos")
    client = TestClient(
        create_api("secret", desk, files=files), base_url="http://127.0.0.1", headers=HEADERS
    )
    made = client.post("/api/workbook/new").json()
    assert (made["name"], made["is_new"]) == ("Libro1", True)
    assert client.get("/api/workbook/sheets/0").json()["shows_grid"] is False
    refused = client.post("/api/workbook/save")
    assert (refused.status_code, "Guardar como" in refused.json()["detail"]) == (400, True)
    saved = client.post("/api/workbook/save-as", json={"path": str(tmp_path / "a.xlsx")}).json()
    assert (saved["name"], saved["is_new"]) == ("a.xlsx", False)
    files.close()


def test_a_csv_through_the_api(tmp_path) -> None:
    path = tmp_path / "datos.csv"
    path.write_bytes(b"007;1,5\r\n")
    desk = WorkbookDesk()
    client = TestClient(
        create_api("secret", desk, files=FileDesk(desk)),
        base_url="http://127.0.0.1",
        headers=HEADERS,
    )
    opened = client.post("/api/workbook/open", json={"path": str(path)}).json()
    assert opened["text"] == {"delimiter": ";", "decimal": ",", "encoding": "cp1252"}
    text = {"delimiter": ",", "decimal": ".", "encoding": "utf-8"}
    saved = {"path": str(tmp_path / "otro.csv"), "sheet": 0, "text": text}
    assert client.post("/api/workbook/save-as", json=saved).json()["text"] == text
    assert (tmp_path / "otro.csv").read_bytes() == b"007,1.5\r\n"
    assert client.post("/api/workbook/save?sheet=0", json={}).json()["unsaved"] is False
    comma = client.post("/api/workbook/open", json={"path": str(path), "text": text}).json()
    assert comma["text"] == text
    desk.add_sheet(1)
    desk.edit(1, 1, 1, "otra")
    second = {"path": str(tmp_path / "segunda.csv"), "sheet": 1, "text": text}
    assert client.post("/api/workbook/save-as", json=second).status_code == 200
    assert (tmp_path / "segunda.csv").read_bytes() == b"otra\r\n"
    desk.edit(1, 1, 1, "nueva")
    assert client.post("/api/workbook/save?sheet=1", json={}).status_code == 200
    assert (tmp_path / "segunda.csv").read_bytes() == b"nueva\r\n"
    for wrong in ({"delimiter": '"'}, {"delimiter": ""}, {"decimal": "x"}, {"encoding": "nada"}):
        body = {"path": str(path), "text": text | wrong}
        assert client.post("/api/workbook/open", json=body).status_code == 422
