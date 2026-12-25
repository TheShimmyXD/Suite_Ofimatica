"""Los ajustes de página por la API: se ponen, se deshacen y se guardan con el libro."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.run import create_api
from paths import FIXTURES_DIR
from tests.fixtures.printed_book import SHEETS

HEADERS = {"Authorization": "Bearer secret", "Origin": "tauri://localhost"}
URL = "/api/printing/sheets/0/settings"


def opened(tmp_path: Path, name: str) -> TestClient:
    desk = WorkbookDesk()
    desk.open(Path(shutil.copyfile(FIXTURES_DIR / name, tmp_path / "libro.xlsx")))
    return TestClient(create_api("secret", desk), base_url="http://127.0.0.1", headers=HEADERS)


@pytest.fixture
def client(tmp_path):
    return opened(tmp_path, "printing.xlsx")


def pages(client: TestClient) -> dict:
    return client.post("/api/printing/pages", json={"sheets": [0]}).json()["sheets"][0]


def test_the_settings_change_the_pages_and_are_undone(client):
    old, count = client.get(URL).json(), pages(client)
    wanted = {**old, "paper": 9, "is_landscape": True, "fit": [1, 1]}
    edited = client.post(URL, json=wanted).json()
    assert (edited["sheet"], edited["area"], edited["state"]["unsaved"]) == (0, None, True)
    assert client.get(URL).json() == wanted
    assert pages(client)["pages"] == 1
    # Al deshacer queda como en el disco: no hay nada que guardar.
    assert client.post("/api/workbook/undo").json()["state"]["unsaved"] is False
    assert client.get(URL).json() == old
    assert pages(client) == count
    client.post("/api/workbook/redo")
    assert client.get(URL).json() == wanted


def test_the_same_settings_are_not_a_change(client):
    edited = client.post(URL, json=client.get(URL).json()).json()
    assert edited["state"] == {"unsaved": False, "can_undo": False, "can_redo": False}


def test_they_are_saved_and_can_be_undone_after(client, tmp_path):
    old = client.get(URL).json()
    edit = {"row": 1, "column": 1, "text": "otra cosa"}
    client.post("/api/workbook/sheets/0/edit", json=edit)
    client.post(URL, json={**old, "fit": [1, 0]})
    assert client.post("/api/workbook/save", json={"sheet": 0}).status_code == 200
    saved = tmp_path / "copia.xlsx"
    shutil.copyfile(tmp_path / "libro.xlsx", saved)
    client.post("/api/workbook/undo")
    assert client.get(URL).json() == old
    client.post("/api/workbook/open", json={"path": str(saved)})
    assert client.get(URL).json()["fit"] == [1, 0]
    assert client.get("/api/workbook/sheets/0/cells?area=A1:A1").json() != {}


def test_what_is_refused(client):
    old = client.get(URL).json()
    answer = client.post(URL, json={**old, "scale": 5})
    assert (answer.status_code, answer.json()["detail"]) == (400, "La escala va de 10 a 400 %.")
    missing = client.get(f"/api/printing/sheets/{len(SHEETS)}/settings")
    assert "no tiene esa hoja" in missing.json()["detail"]


def test_a_protected_sheet_also_changes(tmp_path):
    client = opened(tmp_path, "protected.xlsx")
    old = client.get(URL).json()
    assert client.post(URL, json={**old, "is_landscape": True}).status_code == 200
    assert client.get(URL).json()["is_landscape"] is True
