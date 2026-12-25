"""Rutas para comparar: lo que cambió y la otra versión, que se lee como el libro abierto."""

from __future__ import annotations

import shutil

import pytest
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.run import create_api
from paths import FIXTURES_DIR

HEADERS = {"Authorization": "Bearer secret", "Origin": "tauri://localhost"}


@pytest.fixture
def client(tmp_path) -> TestClient:
    path = shutil.copyfile(FIXTURES_DIR / "structure.xlsx", tmp_path / "libro.xlsx")
    api = create_api("secret", WorkbookDesk())
    client = TestClient(api, base_url="http://127.0.0.1", headers=HEADERS)
    client.post("/api/workbook/open", json={"path": str(path)})
    client.post("/api/workbook/sheets/0/edit", json={"row": 4, "column": 2, "text": "41"})
    client.post("/api/workbook/save")
    return client


def test_compares_with_the_backup_and_serves_it(client):
    found = client.post("/api/comparison/backup").json()
    assert found["book"]["name"] == "libro.respaldo.xlsx"
    # Las otras dos salen de una matriz que el libro trae sin calcular.
    assert found["counts"] == {"value": 1, "result": 2, "sheets": 0}
    spot = {"top": 4, "left": 2, "bottom": 4, "right": 2}
    assert found["pairs"][0]["differences"][0] == {
        "kind": "value", "old": spot, "new": spot, "parts": [], "before": "40", "after": "41"
    }  # fmt: skip
    assert found["pairs"][0]["rows"] == [{"old": 1, "new": 1, "count": 1048576}]
    for base, text in (("comparison", "40"), ("workbook", "41")):
        cells = client.get(f"/api/{base}/sheets/0/cells", params={"area": "B4:B4"}).json()["cells"]
        assert cells[0]["text"] == text
    layouts = [client.get(f"/api/{base}/sheets/0").json() for base in ("comparison", "workbook")]
    assert layouts[0] == layouts[1]
    assert client.get("/api/comparison/styles").json()["styles"]


def test_compares_with_another_file(client):
    path = str(FIXTURES_DIR / "structure.xlsx")
    found = client.post("/api/comparison/file", json={"path": path}).json()
    assert found["counts"]["value"] == 1
    missing = client.post("/api/comparison/file", json={"path": "/no/existe.xlsx"})
    assert missing.status_code == 400


def test_closing_leaves_nothing_to_read(client):
    client.post("/api/comparison/backup")
    assert client.post("/api/comparison/close").json() == {}
    answer = client.get("/api/comparison/styles")
    assert answer.status_code == 400
    assert "No se está comparando" in answer.json()["detail"]
