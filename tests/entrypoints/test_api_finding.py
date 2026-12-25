"""La ventana busca y reemplaza."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.finding import finding_router
from entrypoints.api.protection import add_protection_answer
from entrypoints.api.workbook import add_error_answers, workbook_router
from paths import FIXTURES_DIR
from tests.fixtures.protected_book import SHEETS

SHEET = "/api/workbook/sheets/0"


def window(name: str) -> TestClient:
    desk, api = WorkbookDesk(), FastAPI()
    desk.open(FIXTURES_DIR / name)
    api.include_router(workbook_router(desk))
    api.include_router(finding_router(desk))
    add_error_answers(api)
    add_protection_answer(api)
    return TestClient(api)


@pytest.fixture
def client() -> TestClient:
    return window("sorting.xlsx")


def find(client: TestClient, what: str, row: int = 1, column: int = 1, **more) -> dict:
    body = {"what": what, "row": row, "column": column, "area": "A1:G9", **more}
    return client.post(f"{SHEET}/find", json=body).json()


def test_it_goes_from_one_to_the_next_and_starts_over(client):
    first = find(client, "pe")
    assert first == {"count": 1, "position": 1, "spot": {"row": 2, "column": 1}}
    places = []
    row, column = 1, 1
    for _ in range(4):
        found = find(client, "an", row, column)
        row, column = found["spot"]["row"], found["spot"]["column"]
        places.append((row, column, found["position"]))
    assert places == [(1, 2, 1), (3, 1, 2), (8, 1, 3), (9, 1, 4)]
    assert find(client, "an", row, column)["position"] == 1


def test_it_goes_backwards_too(client):
    assert find(client, "an", 1, 1, backwards=True)["position"] == 4
    assert find(client, "an", 8, 1, backwards=True)["position"] == 2


def test_nothing_found_is_not_an_error(client):
    assert find(client, "no está") == {"count": 0, "position": 0, "spot": None}


def test_the_options_of_the_box_count(client):
    assert find(client, "MANZANA")["count"] == 1
    assert find(client, "MANZANA", match_case=True)["count"] == 0
    assert find(client, "anan", whole=True)["count"] == 0
    # La fila 6 está oculta: solo se busca en la barra.
    assert find(client, "árbol")["count"] == 1
    assert find(client, "árbol", in_values=True)["count"] == 0


def test_with_an_area_it_stays_inside(client):
    assert find(client, "an", area="A1:A5") == {
        "count": 1,
        "position": 1,
        "spot": {"row": 3, "column": 1},
    }


def test_it_says_how_many_cells_of_an_array_stay():
    client = window("formulas.xlsx")
    done = client.post(f"{SHEET}/replace", json={"what": "0", "new": "1", "area": "D1:D3"})
    assert (done.json()["count"], done.json()["arrays"]) == (0, 3)


def test_replacing_all_is_one_change_and_says_how_many(client):
    body = {"what": "an", "new": "AN", "area": "A2:A9"}
    done = client.post(f"{SHEET}/replace", json=body).json()
    assert (done["count"], done["stopped_at"], done["arrays"]) == (3, None, 0)
    assert find(client, "AN", match_case=True)["count"] == 3
    # El encabezado B1 (Cantidad) queda fuera del área.
    assert find(client, "Cantidad", match_case=True)["count"] == 1
    client.post("/api/workbook/undo")
    assert find(client, "AN", match_case=True)["count"] == 0


def test_without_area_the_whole_sheet_changes(client):
    client.post(f"{SHEET}/replace", json={"what": "Cantidad", "new": "Total"})
    assert find(client, "Total")["spot"] == {"row": 1, "column": 2}


def test_it_says_which_formula_would_be_broken(client):
    client.post(f"{SHEET}/edit", json={"row": 2, "column": 20, "text": "=SUM(B2)"})
    body = {"what": "B2", "new": "B2+*", "area": "T2:T2"}
    done = client.post(f"{SHEET}/replace", json=body).json()
    assert (done["count"], done["stopped_at"]) == (0, {"row": 2, "column": 20})
    assert done["edited"]["area"] is None


def test_replacing_nothing_leaves_the_book_as_it_was(client):
    done = client.post(f"{SHEET}/replace", json={"what": "no está", "new": "x"}).json()
    assert done["count"] == 0 and not done["edited"]["state"]["unsaved"]


def test_a_locked_cell_is_not_replaced():
    client = window("protected.xlsx")
    sheet = f"/api/workbook/sheets/{list(SHEETS).index('Cerrada')}"
    refused = client.post(f"{sheet}/replace", json={"what": "Bloqueada", "new": "x"})
    assert refused.status_code == 423
    done = client.post(f"{sheet}/replace", json={"what": "Nombre", "new": "x"})
    assert done.json()["count"] == 1


def find_all(client: TestClient, what: str, **more) -> dict:
    return client.post(f"{SHEET}/find/all", json={"what": what, **more}).json()


def test_the_list_says_the_name_the_value_and_the_formula_of_each_cell(client):
    found = find_all(client, "20", area="A1:G4")
    places = [(cell["row"], cell["column"]) for cell in found["cells"]]
    assert found["count"] == len(places) and places == sorted(places)
    by_place = {(cell["row"], cell["column"]): cell for cell in found["cells"]}
    # El nombre es el que lleva a esa sola celda, y el valor va con su formato.
    assert by_place[4, 2]["name"] == "Celda" and by_place[4, 2]["value"] == "$20,00"
    assert by_place[4, 2]["formula"] is None
    assert [cell["name"] for place, cell in by_place.items() if place != (4, 2)] == [None] * (
        len(places) - 1
    )
    client.post(f"{SHEET}/edit", json={"row": 4, "column": 2, "text": "21"})
    doubled = find_all(client, "=", area="D4")["cells"]
    assert [(cell["value"], cell["formula"][0]) for cell in doubled] == [("42", "=")]


def test_the_list_looks_where_it_is_told(client):
    assert find_all(client, "kiwi") == {"count": 0, "cells": []}
    shown = find_all(client, "$20,00", area="B4", in_values=True)
    assert (shown["count"], find_all(client, "$20,00", area="B4")["count"]) == (1, 0)


def test_a_long_list_is_cut_and_says_how_many_there_are(client, monkeypatch):
    monkeypatch.setattr("app.finding_desk.MAX_LISTED", 2)
    found = find_all(client, "an")
    assert found["count"] == 4 and len(found["cells"]) == 2
