"""Rutas del libro, por HTTP y con la misma guardia que usa la ventana."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.run import create_api
from paths import FIXTURES_DIR

BOOK = FIXTURES_DIR / "cells.xlsx"
HEADERS = {"Authorization": "Bearer secret", "Origin": "tauri://localhost"}


def client_for(desk: WorkbookDesk) -> TestClient:
    return TestClient(create_api("secret", desk), base_url="http://127.0.0.1", headers=HEADERS)


@pytest.fixture
def client() -> TestClient:
    return client_for(WorkbookDesk())


def test_without_token_there_is_no_book(client):
    answer = client.get("/api/workbook", headers={"Authorization": ""})
    assert answer.status_code == 401


def test_window_opens_the_requested_book():
    client = client_for(WorkbookDesk(BOOK))
    assert client.get("/api/workbook").json() == {"book": None, "requested": str(BOOK)}
    opened = client.post("/api/workbook/open", json={"path": str(BOOK)}).json()
    assert opened["name"] == "cells.xlsx"
    assert opened["tabs"] == [{"index": 0, "name": "Hoja1", "has_cells": True}]
    assert client.get("/api/workbook").json() == {"book": opened, "requested": None}


def test_layout_and_cells(client):
    client.post("/api/workbook/open", json={"path": str(BOOK)})
    layout = client.get("/api/workbook/sheets/0").json()
    assert (layout["rows"], layout["columns"]) == (4, 3)
    cells = client.get("/api/workbook/sheets/0/cells", params={"area": "A1:A1"}).json()["cells"]
    look = {"style": 1, "color": None, "fill": None}
    assert cells == [{"row": 1, "column": 1, "text": "Inventario", "kind": "text", **look}]
    assert client.get("/api/workbook/styles").json()["styles"][1]["bold"]
    assert client.post("/api/workbook/recalculate").json() == {"sheets": []}


def test_errors_reach_the_window_with_their_message(client, tmp_path):
    page = tmp_path / "page.xlsx"
    page.write_bytes(b"<HTML></HTML>")
    answer = client.post("/api/workbook/open", json={"path": str(page)})
    assert answer.status_code == 400
    assert "página web" in answer.json()["detail"]
    answer = client.get("/api/workbook/sheets/0/cells", params={"area": "nada"})
    assert (answer.status_code, answer.json()["detail"]) == (400, "El rango pedido no es válido.")
