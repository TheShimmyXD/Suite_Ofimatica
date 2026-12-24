"""La ventana escribe con aviso y pide la lista y el mensaje de una celda."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.run import create_api
from paths import FIXTURES_DIR

TYPED, LISTED = "/api/workbook/sheets/1", "/api/workbook/sheets/2"


@pytest.fixture
def client():
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "validated.xlsx")
    headers = {"Authorization": "Bearer clave"}
    return TestClient(create_api("clave", desk), base_url="http://127.0.0.1", headers=headers)


def test_writing_answers_with_the_change_or_with_the_alert(client):
    body = {"row": 4, "column": 2, "text": "5"}
    assert client.post(f"{TYPED}/edit", json=body).json()["area"]["top"] == 4
    refused = client.post(f"{TYPED}/edit", json={**body, "text": "9"})
    assert refused.status_code == 409
    text = "Va de 1 a 7.\n\n¿Desea continuar?"
    assert refused.json() == {
        "detail": text,
        "alert": {"severity": "warning", "title": "Ojo", "text": text},
    }
    accepted = client.post(f"{TYPED}/edit", json={**body, "text": "9", "accepted": True})
    assert accepted.status_code == 200
    assert client.get(f"{TYPED}/entry?cell=B4").json()["text"] == "9"


def test_the_rule_comes_with_the_cell_and_the_choices_apart(client):
    rule = client.get(f"{LISTED}/entry?cell=B2").json()["rule"]
    assert rule == {"has_list": True, "title": "", "text": ""}
    assert client.get(f"{LISTED}/entry?cell=A2").json()["rule"] is None
    assert client.get(f"{LISTED}/choices?cell=B2").json() == {
        "items": ["uno", "dos", "tres"],
        "picked": 1,
        "note": None,
    }


def test_an_item_is_picked_by_how_it_looks(client):
    body = {"row": 10, "column": 2, "item": "15/03/2023"}
    assert client.post(f"{LISTED}/choices", json=body).json()["area"]["top"] == 10
    assert client.get(f"{LISTED}/entry?cell=B10").json()["text"] == "45000"


def test_a_text_that_excel_does_not_take_is_still_an_error(client):
    answer = client.post(f"{TYPED}/edit", json={"row": 2, "column": 2, "text": "=SUMA("})
    assert answer.status_code == 400 and answer.json()["detail"]
    assert client.get(f"{TYPED}/choices?cell=nada!").status_code == 400
