"""Rutas de notas y enlaces, por HTTP."""

from __future__ import annotations

import pytest

from app.desk import WorkbookDesk
from paths import FIXTURES_DIR
from tests.entrypoints.test_api_workbook import client_for

SHEET = "/api/workbook/sheets/0"


@pytest.fixture
def client():
    desk = WorkbookDesk(author="Ana")
    desk.open(FIXTURES_DIR / "notes.xlsx")
    return client_for(desk)


def test_notes_are_read_written_and_removed(client):
    found = client.get(f"{SHEET}/annotations").json()
    assert (len(found["notes"]), found["author"], found["locked"]) == (4, "Ana", None)
    assert found["notes"][0]["start"] == {"row": 1, "column": 3, "down": 10, "right": 15}
    assert found["links"][3] == {
        "area": {"top": 17, "left": 1, "bottom": 18, "right": 2},
        "address": "https://example.com/ruta?a=1&b=2",
        "kind": "web",
        "tip": "",
    }
    edited = client.post(f"{SHEET}/notes", json={"cell": "F6", "text": "Ana:\nHola"}).json()
    assert (edited["annotated"], edited["area"]["top"], edited["area"]["left"]) == (True, 6, 6)
    assert len(client.get(f"{SHEET}/annotations").json()["notes"]) == 5
    client.post(f"{SHEET}/notes/remove", json={"area": "A1:Z100"})
    assert client.get(f"{SHEET}/annotations").json()["notes"] == []
    assert client.post("/api/workbook/undo").json()["annotated"]


def test_a_link_is_opened_only_as_shown(client, monkeypatch):
    seen = []
    monkeypatch.setattr("app.desk.open_address", lambda address: not seen.append(address))
    body = {"cell": "A14", "address": "https://example.com/"}
    assert client.post(f"{SHEET}/links/open", json=body).json() == {}
    answer = client.post(f"{SHEET}/links/open", json={**body, "address": "https://otra.com/"})
    assert (answer.status_code, seen) == (400, ["https://example.com/"])


def test_a_cell_out_of_the_sheet_is_refused(client):
    for cell in ("A0", "nada", "XFE1"):
        answer = client.post(f"{SHEET}/notes", json={"cell": cell, "text": "x"})
        assert (answer.status_code, answer.json()["detail"]) == (
            400,
            "El rango pedido no es válido.",
        )
