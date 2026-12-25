"""Rutas del libro, por HTTP y con la misma guardia que usa la ventana."""

from __future__ import annotations

import shutil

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
    tab = {"index": 0, "name": "Hoja1", "has_cells": True, "color": None}
    assert (opened["tabs"], opened["hidden"]) == ([tab], [])
    assert client.get("/api/workbook").json() == {"book": opened, "requested": None}


def test_layout_and_cells(client):
    client.post("/api/workbook/open", json={"path": str(BOOK)})
    layout = client.get("/api/workbook/sheets/0").json()
    assert (layout["rows"], layout["columns"]) == (4, 3)
    cells = client.get("/api/workbook/sheets/0/cells", params={"area": "A1:A1"}).json()["cells"]
    look = {"style": 1, "color": None, "fill": None, "runs": [], "look": None, "bar": None}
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


def test_edit_undo_and_save_by_http(client, tmp_path):
    path = tmp_path / "copia.xlsx"
    path.write_bytes(BOOK.read_bytes())
    client.post("/api/workbook/open", json={"path": str(path)})
    body = {"row": 9, "column": 6, "text": "=SUMA(1;2)"}
    edited = client.post("/api/workbook/sheets/0/edit", json=body).json()
    assert edited["area"] == {"top": 9, "left": 6, "bottom": 9, "right": 6}
    assert edited["state"] == {"unsaved": True, "can_undo": True, "can_redo": False}
    entry = client.get("/api/workbook/sheets/0/entry", params={"cell": "F9"}).json()
    assert entry == {
        "text": "=SUM(1;2)", "style": 0, "note": None, "locked": None, "is_hidden": False,
        "rule": None,
    }  # fmt: skip
    params = {"cell": "F1", "down": 1}
    edge = client.get("/api/workbook/sheets/0/edge", params=params).json()
    assert edge == {"row": 9, "column": 6}
    wrong = client.get("/api/workbook/sheets/0/edge", params={"cell": "F1"})
    assert wrong.status_code == 400
    assert client.post("/api/workbook/save").json()["unsaved"] is False
    assert client.post("/api/workbook/undo").json()["state"]["can_redo"]
    assert client.post("/api/workbook/redo").json()["sheet"] == 0
    cleared = client.post("/api/workbook/sheets/0/clear", json={"area": "F9:F9"}).json()
    assert (cleared["sheets"], cleared["resized"]) == ([0], False)
    broken = {**body, "text": "uno\ndos"}
    assert client.post("/api/workbook/sheets/0/edit", json=broken).json()["resized"]
    answer = client.post("/api/workbook/sheets/0/edit", json={**body, "text": "=LARGO()"})
    assert answer.status_code == 400
    assert "Faltan argumentos" in answer.json()["detail"]


def test_drawings_and_their_images(client):
    client.post("/api/workbook/open", json={"path": str(FIXTURES_DIR / "images.xlsx")})
    (drawing,) = client.get("/api/workbook/sheets/0").json()["drawings"]
    assert drawing["end"] == {"row": 8, "column": 5, "down": 0, "right": 0}
    part = drawing["shapes"][0]["picture"]["part"]
    answer = client.get("/api/workbook/images", params={"part": part})
    assert (answer.headers["content-type"], answer.content[:4]) == ("image/png", b"\x89PNG")
    missing = client.get("/api/workbook/images", params={"part": "xl/workbook.xml"})
    assert missing.status_code == 400


def test_format_changes_the_style_and_rejects_what_is_not_valid(client, tmp_path):
    path = tmp_path / "formats.xlsx"
    path.write_bytes((FIXTURES_DIR / "formats.xlsx").read_bytes())
    client.post("/api/workbook/open", json={"path": str(path)})
    url = "/api/workbook/sheets/0/format"
    borders = {"edges": ["bottom"], "line": "double"}
    edited = client.post(url, json={"area": "B2:C2", "bold": True, "borders": borders}).json()
    assert (edited["sheets"], edited["resized"], edited["state"]["unsaved"]) == ([0], True, True)
    cell = client.get("/api/workbook/sheets/0/cells", params={"area": "B2:B2"}).json()["cells"][0]
    assert client.get("/api/workbook/styles").json()["styles"][cell["style"]]["bold"]

    wrong = client.post(url, json={"area": "B2:C2", "fill": "rojo"})
    assert (wrong.status_code, wrong.json()) == (400, {"detail": "El color no es válido."})
    assert client.post(url, json={"area": "B2", "borders": {"edges": ["medio"]}}).status_code == 422


def test_merge_and_split(client, tmp_path):
    path = tmp_path / "formats.xlsx"
    path.write_bytes((FIXTURES_DIR / "formats.xlsx").read_bytes())
    client.post("/api/workbook/open", json={"path": str(path)})
    url = "/api/workbook/sheets/0/merge"
    edited = client.post(url, json={"area": "B8:D9", "kind": "center"}).json()
    assert (edited["sheets"], edited["resized"], edited["state"]["unsaved"]) == ([0], True, True)
    merged = {"top": 8, "left": 2, "bottom": 9, "right": 4}
    assert merged in client.get("/api/workbook/sheets/0").json()["merged"]
    client.post(url, json={"area": "C9", "kind": "split"})
    assert merged not in client.get("/api/workbook/sheets/0").json()["merged"]
    assert client.post(url, json={"area": "B8:D9", "kind": "pegar"}).status_code == 422


def test_decimals_and_number_formats(client, tmp_path):
    path = tmp_path / "formats.xlsx"
    path.write_bytes((FIXTURES_DIR / "formats.xlsx").read_bytes())
    client.post("/api/workbook/open", json={"path": str(path)})

    def name_of(cell: str) -> str:
        style = client.get("/api/workbook/sheets/0/entry", params={"cell": cell}).json()["style"]
        return client.get("/api/workbook/styles").json()["styles"][style]["number_format"]

    # B4 tiene 0.000 y manda sobre C4; una celda vacía también tiene estilo.
    assert (name_of("B4"), name_of("H12")) == ("0,000", "General")
    url = "/api/workbook/sheets/0/decimals"
    edited = client.post(url, json={"area": "B4:C4", "cell": "B4", "step": -1}).json()
    assert edited["area"] == {"top": 4, "left": 2, "bottom": 4, "right": 3}
    assert (name_of("B4"), name_of("C4")) == ("Número", "Número")
    # Un texto en General no tiene decimales.
    assert client.post(url, json={"area": "D2", "cell": "D2", "step": 1}).json()["area"] is None
    assert client.post(url, json={"area": "D2", "cell": "D2", "step": 2}).status_code == 422

    choices = client.get("/api/workbook/format-choices").json()
    # Los tonos de Azul, Énfasis 1, como los da el selector de Excel.
    blues = ["#4472c4", "#d9e1f2", "#b4c6e7", "#8ea9db", "#305496", "#203764"]
    assert choices["colors"][4] == blues
    assert [len(shades) for shades in choices["colors"]] == [6] * 10
    for choice in choices["numbers"]:
        body = {"area": "C2", "number_format": choice["code"]}
        assert client.post("/api/workbook/sheets/0/format", json=body).status_code == 200
        assert name_of("C2") == choice["name"]


def test_status_bar_and_name_box(client):
    client.post("/api/workbook/open", json={"path": str(FIXTURES_DIR / "reading.xlsx")})
    summary = client.get("/api/workbook/sheets/0/summary?area=B1:C1&cell=C1").json()
    assert summary == {"count": 2, "average": "$617,30", "total": "$1.234,60"}
    place = client.get("/api/workbook/sheets/0/find", params={"text": "Columna"}).json()
    assert (place["sheet"], place["whole"], place["area"]["left"]) == (0, True, 3)
    missing = client.get("/api/workbook/sheets/0/find", params={"text": "¿qué?"})
    assert missing.status_code == 400
    assert "«¿qué?» no es una celda" in missing.json()["detail"]
    cells = client.get("/api/workbook/sheets/3/cells?area=B2:B2").json()["cells"]
    assert [run["text"] for run in cells[0]["runs"]] == ["Nota: ", "urgente", " y normal"]


def test_helps_to_write_a_formula(client):
    assert client.get("/api/workbook/helps").status_code == 400
    client.post("/api/workbook/open", json={"path": str(FIXTURES_DIR / "helping.xlsx")})
    helps = client.get("/api/workbook/helps").json()
    functions = {item["name"]: item for item in helps["functions"]}
    assert functions["BUSCAR"]["forms"][1] == ["valor_buscado", "matriz"]
    assert {"name": "Local", "sheet": 1} in helps["names"]
    assert helps["tables"][0]["body"] == {"top": 4, "left": 8, "bottom": 6, "right": 11}


def test_auto_sum_proposes_or_writes_by_http(client):
    client.post("/api/workbook/open", json={"path": str(FIXTURES_DIR / "helping.xlsx")})
    client.post("/api/workbook/recalculate")
    url = "/api/workbook/sheets/2/sum"
    proposed = client.post(url, json={"area": "A4:A4", "cell": "A4"}).json()
    assert proposed["draft"]["text"] == "=SUM(A1:A3)"
    assert proposed["draft"]["pointed"] == {"top": 1, "left": 1, "bottom": 3, "right": 1}
    assert proposed["edited"] is None
    written = client.post(url, json={"area": "A1:A3", "cell": "A1"}).json()
    assert written["draft"] is None
    assert written["selection"] == {"top": 1, "left": 1, "bottom": 4, "right": 1}
    assert written["edited"]["state"]["can_undo"]


def test_lines_and_sheets_come_and_go_by_http(client, tmp_path):
    path = tmp_path / "structure.xlsx"
    shutil.copy(FIXTURES_DIR / "structure.xlsx", path)
    opened = client.post("/api/workbook/open", json={"path": str(path)}).json()
    names = [tab["name"] for tab in opened["tabs"]]
    sheet = "/api/workbook/sheets/0"
    edited = client.post(f"{sheet}/lines", json={"first": 5, "count": 2}).json()
    assert edited["area"] == {"top": 5, "left": 1, "bottom": 6, "right": 16384}
    assert [tab["name"] for tab in edited["book"]["tabs"]] == names
    lines = {"first": 2, "count": 1, "by_columns": True, "deletes": True}
    edited = client.post(f"{sheet}/lines", json=lines).json()
    assert edited["area"] == {"top": 1, "left": 2, "bottom": 1048576, "right": 2}
    added = client.post(f"{sheet}/add").json()
    assert (added["sheet"], len(added["book"]["tabs"])) == (0, len(names) + 1)
    removed = client.post(f"{sheet}/remove").json()
    assert [tab["name"] for tab in removed["book"]["tabs"]] == names
    assert client.post("/api/workbook/undo").json()["book"]["tabs"] == added["book"]["tabs"]
    renamed = client.post(f"{sheet}/name", json={"name": "Otra"}).json()
    assert renamed["book"]["tabs"][0]["name"] == "Otra"
    copied = client.post(f"{sheet}/copy").json()
    assert (copied["sheet"], copied["book"]["tabs"][1]["name"]) == (1, "Otra (2)")
    moved = client.post(f"{sheet}/move", json={"before": 2}).json()
    assert [tab["name"] for tab in moved["book"]["tabs"][:2]] == ["Otra (2)", "Otra"]
    hidden = client.post(f"{sheet}/visible", json={"visible": False}).json()
    assert [tab["name"] for tab in hidden["book"]["hidden"]] == ["Otra (2)"]
    painted = client.post(f"{sheet}/tab-color", json={"color": "FF0000"}).json()
    assert painted["book"]["hidden"][0]["color"] == "#ff0000"
    refused = client.post(f"{sheet}/name", json={"name": "a/b"})
    assert (refused.status_code, bool(refused.json()["detail"])) == (400, True)
    answer = client.post(f"{sheet}/lines", json={"first": 0, "count": 1})
    assert (answer.status_code, "no caben" in answer.json()["detail"]) == (400, True)
