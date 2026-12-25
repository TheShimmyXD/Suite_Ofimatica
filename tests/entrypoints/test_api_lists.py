"""La ventana ordena y filtra listas."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.desk import WorkbookDesk
from entrypoints.api.lists import lists_router
from entrypoints.api.protection import add_protection_answer
from entrypoints.api.workbook import add_error_answers, workbook_router
from paths import FIXTURES_DIR
from tests.app.test_filtering import changed_book
from tests.fixtures.protected_book import SHEETS

SHEET = "/api/workbook/sheets/0"
WHOLE = {"top": 1, "left": 1, "bottom": 9, "right": 7}
AT = {"area": "B4"}
B4 = {"top": 4, "left": 2, "bottom": 4, "right": 2}


def window(name: str | Path) -> TestClient:
    desk, api = WorkbookDesk(), FastAPI()
    desk.open(FIXTURES_DIR / name)
    api.include_router(workbook_router(desk))
    api.include_router(lists_router(desk))
    add_error_answers(api)
    add_protection_answer(api)
    return TestClient(api)


@pytest.fixture
def client() -> TestClient:
    return window("sorting.xlsx")


def column(client: TestClient, letter: str, sheet: str = SHEET, rows: str = "2:9") -> list[str]:
    first, last = rows.split(":")
    area = f"{letter}{first}:{letter}{last}"
    cells = client.get(f"{sheet}/cells?area={area}").json()["cells"]
    texts = {cell["row"]: cell["text"] for cell in cells}
    return [texts.get(row, "") for row in range(int(first), int(last) + 1)]


def money(*values: int | None) -> list[str]:
    return ["" if value is None else f"${value},00" for value in values]


def filters(client: TestClient, sheet: str = SHEET) -> list[dict]:
    return client.get(sheet).json()["filters"]


def hidden(client: TestClient) -> list[int]:
    return [band["first"] for band in client.get(SHEET).json()["row_bands"] if not band["size"]]


def test_a_button_sorts_the_list_around_a_cell(client):
    active = {"area": "B4", "row": 4, "column": 2}
    up = client.post(f"{SHEET}/sort/cell", json=active).json()
    assert up["state"]["can_undo"] and up["area"] == B4
    assert column(client, "B") == money(5, 10, 10, 20, None, 20, 30, 30)
    client.post(f"{SHEET}/sort/cell", json={**active, "descends": True})
    assert column(client, "B") == money(30, 30, 20, 20, None, 10, 10, 5)


def test_the_box_knows_the_list_and_sorts_by_several_columns(client):
    found = client.get(f"{SHEET}/list?area=B4").json()
    assert found["area"] == WHOLE and found["has_heading"]
    assert found["headings"][:3] == ["Nombre", "Cantidad", "Fecha"]
    keys = [{"column": 2, "descends": True}, {"column": 1}]
    body = {"area": "A1:G9", "keys": keys, "has_heading": True}
    assert client.post(f"{SHEET}/sort", json=body).status_code == 200
    names = ["pera", "Zapote", "banano", "uva", "árbol", "Manzana", "ñame", "mango"]
    assert column(client, "A") == names


def test_case_only_counts_if_it_is_asked_for(client):
    client.post(f"{SHEET}/edit", json={"row": 3, "column": 1, "text": "PERA"})
    client.post(f"{SHEET}/edit", json={"row": 4, "column": 1, "text": "pera"})
    body = {"area": "A3:A4", "keys": [{"column": 1}], "has_heading": False}
    client.post(f"{SHEET}/sort", json=body)
    assert column(client, "A", rows="3:4") == ["PERA", "pera"]
    client.post(f"{SHEET}/sort", json={**body, "exact": True})
    assert column(client, "A", rows="3:4") == ["pera", "PERA"]


def test_without_heading_the_first_row_is_sorted_too(client):
    body = {"area": "A2:G9", "keys": [{"column": 2}], "has_heading": False}
    client.post(f"{SHEET}/sort", json=body)
    assert column(client, "B")[0] == "$5,00"


@pytest.mark.parametrize("keys", [[], [{"column": 1}] * 65])
def test_the_box_takes_from_one_to_64_columns(client, keys):
    body = {"area": "A1:G9", "keys": keys, "has_heading": True}
    assert client.post(f"{SHEET}/sort", json=body).status_code == 422


def test_the_arrows_come_and_go_and_undoing_tells_the_window(client):
    assert filters(client) == []
    added = client.post(f"{SHEET}/filter/toggle", json=AT).json()
    # Las flechas van con las medidas: sin esto la ventana no las volvería a pedir.
    assert added["resized"]
    assert filters(client) == [{"area": WHOLE, "filtering": []}]
    assert client.post("/api/workbook/undo").json()["resized"]
    assert filters(client) == []
    client.post("/api/workbook/redo")
    client.post(f"{SHEET}/filter/toggle", json=AT)
    assert filters(client) == []


# Lo que se pide -> las filas que quedan ocultas.
RULES = [
    ({"values": {"texts": ["$10,00", "$5,00"]}}, [2, 4, 6, 7, 9]),
    ({"values": {"has_blanks": True}}, [2, 3, 4, 5, 7, 8, 9]),
    ({"conditions": [{"comparison": "greaterThan", "text": "15"}]}, [3, 5, 6, 8]),
    (
        {
            "conditions": [
                {"comparison": "greaterThan", "text": "5"},
                {"comparison": "lessThan", "text": "30"},
            ],
            "needs_all": True,
        },
        [2, 6, 7, 8],
    ),
    ({"top": {"count": 2}}, [3, 4, 5, 6, 8, 9]),
    ({"top": {"count": 1, "is_top": False}}, [2, 3, 4, 5, 6, 7, 9]),
    # El 20 % de 7 es 1, y empatan dos; los primeros 20 serían todos.
    ({"top": {"count": 20, "is_percent": True}}, [3, 4, 5, 6, 8, 9]),
    ({"above_average": True}, [3, 5, 6, 8]),
    ({"above_average": False}, [2, 4, 6, 7, 9]),
]


@pytest.mark.parametrize(("rule", "rows"), RULES)
def test_each_kind_of_filter_hides_its_rows(client, rule, rows):
    done = client.post(f"{SHEET}/filter", json={**AT, "column": 2, **rule})
    assert done.status_code == 200
    assert hidden(client) == rows
    assert filters(client)[0]["filtering"] == [2]


def test_dates_are_chosen_by_year_and_typed_as_the_author_writes_them(client):
    chosen = {"values": {"dates": [[2025]]}}
    client.post(f"{SHEET}/filter", json={**AT, "column": 3, **chosen})
    assert hidden(client) == [2, 3, 4, 6, 8, 9]
    typed = {"conditions": [{"comparison": "lessThan", "text": "1/1/2026"}]}
    client.post(f"{SHEET}/filter", json={**AT, "column": 3, **typed})
    assert hidden(client) == [2, 3, 4, 6, 8, 9]


def test_a_typed_date_counts_from_the_first_day_of_the_book(tmp_path):
    part, old = "xl/workbook.xml", b"<sheets>"
    changed_book(tmp_path, "sorting.xlsx", part, old, b'<workbookPr date1904="1"/><sheets>')
    client = window(tmp_path / "sorting.xlsx")
    typed = {"conditions": [{"comparison": "lessThan", "text": "2/1/2030"}]}
    client.post(f"{SHEET}/filter", json={**AT, "column": 3, **typed})
    # Las mismas cifras caen cuatro años y un día después: A3 es el 2/01/2030, y C7, el 1.
    assert hidden(client) == [2, 3, 4, 6, 8, 9]


def test_a_column_stops_filtering_and_the_whole_list_too(client):
    rule = {"values": {"texts": ["$10,00"]}}
    client.post(f"{SHEET}/filter", json={**AT, "column": 2, **rule})
    client.post(f"{SHEET}/filter", json={**AT, "column": 1, "values": {"texts": ["ñame"]}})
    assert filters(client)[0]["filtering"] == [1, 2]
    client.post(f"{SHEET}/filter", json={**AT, "column": 1})
    assert filters(client)[0]["filtering"] == [2]
    client.post(f"{SHEET}/edit", json={"row": 3, "column": 2, "text": "11"})
    assert 3 not in hidden(client)
    client.post(f"{SHEET}/filter/reapply", json=AT)
    assert 3 in hidden(client)
    client.post(f"{SHEET}/filter/clear", json=AT)
    assert (filters(client)[0]["filtering"], hidden(client)) == ([], [])


def test_the_arrows_of_a_table_come_apart():
    client = window("structure.xlsx")
    sheet = "/api/workbook/sheets/2"
    client.post(f"{sheet}/filter", json={"area": "F4", "column": 6, "values": {"texts": ["1"]}})
    found = filters(client, sheet)
    assert [view["filtering"] for view in found] == [[], [6], []]
    assert found[1]["area"] == {"top": 3, "left": 6, "bottom": 5, "right": 7}
    # El cuadro de ordenar toma la tabla entera, con su encabezado.
    listed = client.get(f"{sheet}/list?area=G5").json()
    assert (listed["area"], listed["has_heading"]) == (found[1]["area"], True)
    # Los totales no se ordenan.
    totals = client.get(f"{sheet}/list?area=B4").json()
    assert totals["area"] == {"top": 3, "left": 2, "bottom": 7, "right": 4}


def test_a_broken_filter_does_not_hide_the_sheet(tmp_path):
    name = "protected.xlsx"
    part, old = "xl/worksheets/sheet1.xml", b'<autoFilter ref="H2:I5"/>'
    book = changed_book(tmp_path, name, part, old, b'<autoFilter ref="nada"/>')
    assert book.filter_views(0) == []


def protected(name: str) -> str:
    return f"/api/workbook/sheets/{list(SHEETS).index(name)}"


SMALLER = {
    "area": "I3",
    "column": 9,
    "conditions": [{"comparison": "lessThan", "text": "3"}],
}


def test_a_protected_sheet_filters_only_with_its_permission():
    client = window("protected.xlsx")
    refused = client.post(f"{protected('Cerrada')}/filter", json=SMALLER)
    assert refused.status_code == 423 and "filtrar" in refused.json()["detail"]
    # Esconde filas aunque la hoja no deje cambiarlas de alto.
    sheet = protected("autoFilter")
    assert client.post(f"{sheet}/filter", json=SMALLER).status_code == 200
    assert filters(client, sheet)[0]["filtering"] == [9]


def test_a_protected_sheet_sorts_only_with_its_permission():
    client = window("protected.xlsx")
    active = {"area": "I3", "row": 3, "column": 9}
    refused = client.post(f"{protected('Cerrada')}/sort/cell", json=active)
    assert refused.status_code == 423 and "ordenar" in refused.json()["detail"]
    assert client.get(f"{protected('Cerrada')}/list?area=I3").status_code == 423
    sheet = protected("sort")
    assert client.post(f"{sheet}/sort/cell", json=active).status_code == 200
    assert column(client, "I", sheet, "3:5") == ["1", "2", "3"]
    # Con permiso de ordenar, las bloqueadas siguen sin moverse.
    locked = {"area": "A2:B3", "keys": [{"column": 2, "descends": True}], "has_heading": False}
    assert client.post(f"{sheet}/sort", json=locked).status_code == 423
