"""Rutas de copiar, cortar, pegar y rellenar, por HTTP."""

from __future__ import annotations

import pytest

from app.desk import WorkbookDesk
from paths import FIXTURES_DIR
from tests.entrypoints.test_api_workbook import client_for

SHEET = "/api/workbook/sheets/0"


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "copia.xlsx"
    path.write_bytes((FIXTURES_DIR / "copying.xlsx").read_bytes())
    client = client_for(WorkbookDesk())
    client.post("/api/workbook/open", json={"path": str(path)})
    return client


def sent(client, path: str, **body) -> dict:
    answer = client.post(f"{SHEET}/{path}", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()["area"]


def entry(client, cell: str, sheet: int = 0) -> str:
    path = f"/api/workbook/sheets/{sheet}/entry"
    return client.get(path, params={"cell": cell}).json()["text"]


def spots(text: str) -> dict:
    top, left, bottom, right = map(int, text.split())
    return {"top": top, "left": left, "bottom": bottom, "right": right}


def test_copy_gives_the_text(client):
    answer = client.get(f"{SHEET}/text", params={"area": "A10:A13"})
    assert answer.json() == {"text": "1\r\n2\r\n4\r\n"}


def test_paste_takes_the_kind_and_the_turn(client):
    assert sent(client, "paste", sheet=0, source="B2:B3", area="J2") == spots("2 10 3 10")
    assert entry(client, "J2") == "=I2*2"
    body = {"sheet": 0, "source": "B2:B3", "area": "J2", "kind": "values", "turns": True}
    assert sent(client, "paste", **body) == spots("2 10 2 11")
    assert entry(client, "K2") == "40"


def test_cut_goes_from_the_sheet_of_the_body_to_the_one_of_the_path(client):
    assert sent(client, "cut", sheet=1, source="B2", area="J9") == spots("9 10 9 10")
    assert (entry(client, "D2"), entry(client, "B2", 1)) == ("=Hoja1!J9+Hoja1!$J$9", "")


def test_fill_repeat_and_text(client):
    assert sent(client, "paste-text", area="J2", text="1\n3\n") == spots("2 10 3 10")
    assert sent(client, "fill", source="J2:J3", area="J2:J4") == spots("2 10 4 10")
    assert entry(client, "J4") == "5"
    sent(client, "fill", source="J2:J3", area="J2:J4", kind="copy")
    assert entry(client, "J4") == "1"
    sent(client, "repeat", area="J2:J3", is_down=True)
    assert entry(client, "J3") == "1"


def test_what_excel_refuses_comes_with_its_reason(client):
    body = {"sheet": 0, "source": "A2:A4", "area": "G2"}
    answer = client.post(f"{SHEET}/paste", json=body)
    assert (answer.status_code, "combinada" in answer.json()["detail"]) == (400, True)
    wrong = client.post(f"{SHEET}/paste", json={**body, "kind": "nada"})
    assert wrong.status_code == 422
