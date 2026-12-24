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
    good = client.post(f"{TYPED}/write", json={"cell": "B4", "text": "5"}).json()
    assert good["alert"] is None and good["edited"]["area"]["top"] == 4
    bad = client.post(f"{TYPED}/write", json={"cell": "B4", "text": "9"}).json()
    assert bad == {
        "edited": None,
        "alert": {
            "severity": "warning",
            "title": "Ojo",
            "text": "Va de 1 a 7.\n\n¿Desea continuar?",
        },
    }
    body = {"cell": "B4", "text": "9", "accepted": True}
    assert client.post(f"{TYPED}/write", json=body).json()["edited"] is not None


def test_the_rule_and_the_choices_of_a_cell(client):
    assert client.get(f"{LISTED}/validation?cell=B2").json() == {
        "rule": {"has_list": True, "title": "", "text": ""}
    }
    assert client.get(f"{LISTED}/validation?cell=A2").json() == {"rule": None}
    assert client.get(f"{LISTED}/validation/choices?cell=B2").json() == {
        "items": ["uno", "dos", "tres"],
        "picked": 1,
        "note": None,
    }


def test_a_text_that_excel_does_not_take_is_still_an_error(client):
    answer = client.post(f"{TYPED}/write", json={"cell": "B2", "text": "=SUMA("})
    assert answer.status_code == 400 and answer.json()["detail"]
    assert client.get(f"{TYPED}/validation?cell=nada!").status_code == 400
