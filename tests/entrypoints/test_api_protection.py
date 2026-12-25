"""Quitar la protección de una hoja por la API, y cómo se dice que no."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.protection import UnprotectRequest
from entrypoints.api.run import create_api
from paths import FIXTURES_DIR
from tests.fixtures.protected_book import PASSWORD, SHEETS

CLOSED = f"/api/workbook/sheets/{list(SHEETS).index('Clave')}"


@pytest.fixture
def client():
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "protected.xlsx")
    headers = {"Authorization": "Bearer clave"}
    return TestClient(create_api("clave", desk), base_url="http://127.0.0.1", headers=headers)


def test_a_locked_cell_says_why_and_opens_with_the_password(client):
    edit = {"row": 2, "column": 2, "text": "9"}
    refused = client.post(f"{CLOSED}/edit", json=edit)
    assert refused.status_code == 400
    assert "protegida" in refused.json()["detail"]
    assert client.get(f"{CLOSED}").json()["protection"] == {
        "asks_key": True,
        "selects_locked": True,
        "selects_free": True,
    }

    wrong = client.post(f"{CLOSED}/unprotect", json={"password": "otra"})
    assert (wrong.status_code, "clave" in wrong.json()["detail"]) == (400, True)
    done = client.post(f"{CLOSED}/unprotect", json={"password": PASSWORD})
    assert done.status_code == 200
    assert done.json()["book"] is not None
    assert client.get(f"{CLOSED}").json()["protection"] is None
    assert client.post(f"{CLOSED}/edit", json=edit).status_code == 200


def test_the_password_is_not_written_in_a_log():
    assert PASSWORD not in repr(UnprotectRequest(password=PASSWORD))
