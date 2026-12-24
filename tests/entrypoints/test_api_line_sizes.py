"""La ventana cambia anchos y altos, los oculta y da formato a líneas enteras."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.line_sizes import line_sizes_router
from entrypoints.api.workbook import add_error_answers, workbook_router
from paths import FIXTURES_DIR

SHEET = "/api/workbook/sheets/0"


@pytest.fixture
def client():
    desk, api = WorkbookDesk(), FastAPI()
    desk.open(FIXTURES_DIR / "sizes.xlsx")
    api.include_router(workbook_router(desk))
    api.include_router(line_sizes_router(desk))
    add_error_answers(api)
    return TestClient(api)


def column_size(client, column: int) -> int:
    layout = client.get(SHEET).json()
    bands = [b for b in layout["column_bands"] if b["first"] <= column <= b["last"]]
    return bands[0]["size"] if bands else layout["column_size"]


def test_dragging_a_column_changes_its_width_and_can_be_undone(client):
    edited = client.post(f"{SHEET}/sizes", json={"first": 2, "last": 3, "pixels": 140}).json()
    assert edited["resized"] and edited["area"]["left"] == 2 and edited["state"]["unsaved"]
    assert [column_size(client, column) for column in (2, 3)] == [140, 140]
    client.post("/api/workbook/undo")
    assert column_size(client, 2) == 103


def test_the_dialog_reads_and_writes_what_excel_shows(client):
    client.post(f"{SHEET}/sizes", json={"first": 2, "last": 2, "of_rows": True, "typed": 25})
    assert client.get(f"{SHEET}/sizes?line=2&of_rows=true").json() == {"size": 25.0}
    client.post(f"{SHEET}/sizes", json={"first": 1, "last": 1, "typed": 8.43})
    assert client.get(f"{SHEET}/sizes?line=1").json() == {"size": 8.43}


def test_a_hidden_column_is_shown_again(client):
    assert column_size(client, 4) == 0
    client.post(f"{SHEET}/sizes", json={"first": 3, "last": 5, "hidden": False})
    assert column_size(client, 4) == 75


@pytest.mark.parametrize("wrong", [{"typed": 300}, {}, {"pixels": 5, "fits": True}])
def test_a_wrong_size_is_explained(client, wrong):
    answer = client.post(f"{SHEET}/sizes", json={"first": 1, "last": 1, **wrong})
    assert answer.status_code == 400 or answer.status_code == 422


def test_a_whole_column_takes_a_format(client):
    body = {"area": "H1:H1048576", "fill": "FFFF00"}
    assert client.post(f"{SHEET}/format", json=body).json()["resized"]
    assert any(band["first"] == 8 for band in client.get(SHEET).json()["column_styles"])
