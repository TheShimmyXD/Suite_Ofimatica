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
