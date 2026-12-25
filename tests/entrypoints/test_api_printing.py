"""El PDF por la API: qué páginas salen, dónde queda y qué se rechaza."""

from __future__ import annotations

import re
import shutil
import zipfile
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import printing_desk
from app.desk import WorkbookDesk
from entrypoints.api.run import create_api
from paths import FIXTURES_DIR
from services.printing.printers import Printer
from tests.fixtures.printed_book import SHEETS

HEADERS = {"Authorization": "Bearer secret", "Origin": "tauri://localhost"}


@pytest.fixture
def client(tmp_path):
    book = shutil.copyfile(FIXTURES_DIR / "printing.xlsx", tmp_path / "libro.xlsx")
    desk = WorkbookDesk()
    desk.open(Path(book))
    return TestClient(create_api("secret", desk), base_url="http://127.0.0.1", headers=HEADERS)


def drawn(raw: bytes) -> list[bytes]:
    """
    Lo que dibuja cada página, sin las letras: su número en el archivo depende de cuáles usó antes.
    """
    found = []
    for part in re.findall(rb"/Length \d+\n>>\nstream\r?\n(.*?)endstream", raw, re.S):
        content = zlib.decompress(part)
        if content.startswith(b"1 0 0 1 0 0 cm"):
            content = re.sub(rb"\((?:[^()\\]|\\.)*\)", b"()", content, flags=re.S)
            found.append(re.sub(rb"/F\d+\+\d+", b"/F", content))
    return found


def pages_in(raw: bytes) -> int:
    return int(re.search(rb"/Count (\d+)", raw)[1])


def test_pages_of_each_sheet(client):
    names = list(SHEETS)
    wanted = [names.index("fit_page"), names.index("plain")]
    found = client.post("/api/printing/pages", json={"sheets": wanted}).json()["sheets"]
    # En el orden de las pestañas; la que se ajusta a una página dice con qué escala.
    assert [(item["sheet"], item["pages"]) for item in found] == [(0, 6), (wanted[0], 1)]
    assert found[0]["scale"] == 100
    assert found[1]["scale"] < 100


def test_all_the_sheets(client):
    assert len(client.post("/api/printing/pages", json={}).json()["sheets"]) == len(SHEETS)


def test_a_hidden_sheet_is_printed_only_when_asked(client, tmp_path):
    path = tmp_path / "oculta.xlsx"
    with zipfile.ZipFile(FIXTURES_DIR / "printing.xlsx") as old, zipfile.ZipFile(path, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "xl/workbook.xml":
                data = data.replace(b'<sheet name="plain"', b'<sheet state="hidden" name="plain"')
            new.writestr(name, data)
    client.post("/api/workbook/open", json={"path": str(path)})
    shown = client.post("/api/printing/pages", json={}).json()["sheets"]
    assert [item["sheet"] for item in shown] == list(range(1, len(SHEETS)))
    asked = client.post("/api/printing/pages", json={"sheets": [0]}).json()["sheets"]
    assert [item["sheet"] for item in asked] == [0]


def test_the_pdf_has_the_changes_not_saved_yet(client, tmp_path):
    target = tmp_path / "salida.PDF"
    first = client.post("/api/printing/pdf", json={"path": str(target), "sheets": [0]})
    assert first.json() == {"path": str(target), "name": "salida.PDF", "pages": 6}
    raw = target.read_bytes()
    assert pages_in(raw) == 6
    edit = {"row": 1, "column": 1, "text": "otra cosa"}
    assert client.post("/api/workbook/sheets/0/edit", json=edit).status_code == 200
    client.post("/api/printing/pdf", json={"path": str(target), "sheets": [0]})
    assert target.read_bytes() != raw
    # El libro del disco no se toca y no queda ningún temporal.
    same = (tmp_path / "libro.xlsx").read_bytes()
    assert same == (FIXTURES_DIR / "printing.xlsx").read_bytes()
    assert sorted(item.name for item in tmp_path.iterdir()) == ["libro.xlsx", "salida.PDF"]


def test_the_preview_is_one_page_with_its_own_number(client, tmp_path):
    names = list(SHEETS)
    wanted = [0, names.index("fit_page")]
    whole = tmp_path / "todo.pdf"
    client.post("/api/printing/pdf", json={"path": str(whole), "sheets": wanted})
    assert pages_in(whole.read_bytes()) == 7
    raws = []
    for page in (1, 6, 7):
        answer = client.post("/api/printing/preview", json={"sheets": wanted, "page": page})
        assert answer.headers["content-type"] == "application/pdf"
        assert pages_in(answer.content) == 1
        raws.append(drawn(answer.content)[0])
    # Son las mismas del PDF entero.
    all_pages = drawn(whole.read_bytes())
    assert raws == [all_pages[0], all_pages[5], all_pages[6]]
    for page in (0, 8):
        answer = client.post("/api/printing/preview", json={"sheets": wanted, "page": page})
        assert (answer.status_code, "ya no existe" in answer.json()["detail"]) == (400, True)


def test_print_sends_the_pdf_to_the_printer(client, monkeypatch):
    sent = []
    monkeypatch.setattr(printing_desk, "find_printers", lambda: [Printer("HP", True, True)])
    monkeypatch.setattr(printing_desk, "send_to_printer", lambda *given: sent.append(given))
    order = {"printer": "HP", "copies": 3, "sheets": [0]}
    assert client.post("/api/printing/print", json=order).json() == {"printer": "HP", "pages": 6}
    raw, *rest = sent[0]
    assert (pages_in(raw), rest) == (6, ["HP", 3, "libro", 1])
    # Dos hojas de papel distinto: lo decide la impresora.
    mixed = [0, list(SHEETS).index("a4")]
    client.post("/api/printing/print", json={**order, "sheets": mixed})
    assert sent[1][-1] is None


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"copies": 0}, "de 1 a 999"),
        ({"copies": 1000}, "de 1 a 999"),
        ({"printer": "Otra"}, "ya no está"),
        ({"sheets": []}, "No hay nada que imprimir"),
    ],
)
def test_what_is_not_printed(client, monkeypatch, change, said):
    monkeypatch.setattr(printing_desk, "find_printers", lambda: [Printer("HP", True, True)])
    monkeypatch.setattr(printing_desk, "send_to_printer", lambda *_: pytest.fail("imprimió"))
    order = {"printer": "HP", "copies": 1, "sheets": [0], **change}
    answer = client.post("/api/printing/print", json=order)
    assert answer.status_code == 400
    assert said in answer.json()["detail"]


def test_the_printers_of_the_system(client, monkeypatch):
    monkeypatch.setattr(printing_desk, "find_printers", lambda: [Printer("HP", True, False)])
    found = client.get("/api/printing/printers").json()
    assert found == {"printers": [{"name": "HP", "is_ready": True, "is_default": False}]}


@pytest.mark.parametrize(
    ("name", "sheets", "said"),
    [
        ("libro.xlsx", [0], "terminar en .pdf"),
        ("salida.pdf", [], "No hay nada que imprimir"),
        ("salida.pdf", [500], "no tiene esa hoja"),
        ("no_existe/salida.pdf", [0], "No se pudo guardar salida.pdf"),
    ],
)
def test_what_is_refused(client, tmp_path, name, sheets, said):
    answer = client.post("/api/printing/pdf", json={"path": str(tmp_path / name), "sheets": sheets})
    assert answer.status_code == 400
    assert said in answer.json()["detail"]
    assert [item.name for item in tmp_path.iterdir()] == ["libro.xlsx"]
