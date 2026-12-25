"""Quitar la protección de una hoja por la API, y cómo se dice que no."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.protection import UnprotectRequest
from entrypoints.api.run import create_api
from paths import FIXTURES_DIR
from tests.fixtures.protected_book import PASSWORD, SHEETS

NAMES = list(SHEETS)
CLOSED = f"/api/workbook/sheets/{NAMES.index('Clave')}"


@pytest.fixture
def client():
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "protected.xlsx")
    headers = {"Authorization": "Bearer clave"}
    return TestClient(create_api("clave", desk), base_url="http://127.0.0.1", headers=headers)


def test_a_locked_cell_says_why_and_opens_with_the_password(client):
    edit = {"row": 2, "column": 2, "text": "9"}
    refused = client.post(f"{CLOSED}/edit", json=edit)
    assert refused.status_code == 423
    assert "protegida" in refused.json()["detail"]
    protection = client.get(f"{CLOSED}").json()["protection"]
    assert (protection["selects_locked"], protection["selects_free"]) == (True, True)
    assert protection["why"] == refused.json()["detail"]
    assert {"top": 2, "left": 3, "bottom": 7, "right": 3} in protection["free"]

    wrong = client.post(f"{CLOSED}/unprotect", json={"password": "otra"})
    assert (wrong.status_code, "clave" in wrong.json()["detail"]) == (400, True)
    done = client.post(f"{CLOSED}/unprotect", json={"password": PASSWORD})
    assert done.status_code == 200
    assert done.json()["book"]["tabs"][NAMES.index("Clave")]["lock"] is None
    assert client.get(f"{CLOSED}").json()["protection"] is None
    assert client.post(f"{CLOSED}/edit", json=edit).status_code == 200


def test_each_tab_says_how_it_is_unprotected(client):
    tabs = client.get("/api/workbook").json()["book"]["tabs"]
    locks = {tab["name"]: tab["lock"] for tab in tabs}
    assert [locks[name] for name in ("Cerrada", "Clave", "ClaveVieja")] == ["open", "key", "key"]
    assert locks["Restos"] is None


def test_notes_say_why_they_cannot_change(client):
    def locked(name: str) -> str | None:
        path = f"/api/workbook/sheets/{NAMES.index(name)}/annotations"
        return client.get(path).json()["locked"]

    assert "no deja cambiar las notas" in locked("Cerrada")
    assert locked("SinObjetos") is None


def test_the_password_is_not_written_in_a_log():
    assert PASSWORD not in repr(UnprotectRequest(password=PASSWORD))
