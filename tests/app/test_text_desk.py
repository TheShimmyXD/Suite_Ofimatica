"""Un CSV en la ventana: abrirlo, guardarlo, volver a su respaldo y recuperarlo."""

from __future__ import annotations

from pathlib import Path

import pytest

from app import recovery
from app.desk import DeskError, WorkbookDesk
from app.desk_views import TextView
from app.file_desk import FileDesk
from app.workbooks import TextFormat, WorkbookFileError
from domain.sheets.references import Area
from services.delimited.encoding import Encoding

RAW = b"id;valor\r\n007;1.50\r\n008;x\r\n"
POINT = TextFormat(";", ".", Encoding.WINDOWS)


class Session:
    def __init__(self, folder: Path) -> None:
        self.desk = WorkbookDesk()
        self.files = FileDesk(self.desk, folder / "datos")

    def shown(self, row: int, column: int) -> str:
        return self.desk.cells(0, Area(row, column, row, column))[0].text


@pytest.fixture
def path(tmp_path) -> Path:
    found = tmp_path / "datos.csv"
    found.write_bytes(RAW)
    return found


@pytest.fixture
def session(tmp_path):
    made = Session(tmp_path)
    yield made
    made.files.close()


def test_the_window_knows_how_it_is_written(session, path) -> None:
    assert session.files.open(path).text == TextView(";", ".", "cp1252")
    assert [session.shown(2, 1), session.shown(2, 2)] == ["007", "1,50"]
    view = session.files.open(path, TextFormat(";", ",", Encoding.WINDOWS))
    assert view.text.decimal == "," and session.shown(2, 2) == "1.50"
    assert session.files.files().recent[0].name == "datos.csv"


def test_undo_goes_on_after_saving_it_as_a_book(session, path, tmp_path) -> None:
    session.files.open(path)
    session.desk.edit(0, 2, 2, "3")
    view = session.files.save_as(tmp_path / "libro.xlsx")
    assert view.text is None and view.name == "libro.xlsx"
    session.desk.undo()
    session.desk.save()
    assert path.read_bytes() == RAW
    assert session.files.save_as(tmp_path / "x.csv", 0, POINT).text == TextView(";", ".", "cp1252")
    assert (tmp_path / "x.csv").read_bytes() == RAW


def test_only_the_sheet_in_view_is_saved(session, path, tmp_path) -> None:
    session.files.open(path)
    session.desk.add_sheet(1)
    session.desk.edit(1, 1, 1, "otra")
    session.files.save_as(tmp_path / "primera.csv", 0, POINT)
    session.files.save_as(tmp_path / "segunda.csv", 1, POINT)
    assert (tmp_path / "primera.csv").read_bytes() == RAW
    assert (tmp_path / "segunda.csv").read_bytes() == b"otra\r\n"
    session.desk.edit(1, 1, 1, "nueva")
    with pytest.raises(DeskError):
        session.desk.save(5)
    session.desk.save(1)
    assert (tmp_path / "segunda.csv").read_bytes() == b"nueva\r\n"


def test_the_backup_comes_back(session, path) -> None:
    session.files.open(path)
    session.desk.edit(0, 2, 2, "3")
    session.desk.save(0)
    assert path.read_bytes() == RAW.replace(b"1.50", b"3.00")
    session.desk.restore_backup(0)
    session.desk.save(0)
    assert path.read_bytes() == RAW


@pytest.mark.parametrize("has_changed", [False, True])
def test_a_lost_csv_is_recovered(tmp_path, path, monkeypatch, has_changed) -> None:
    monkeypatch.setattr(recovery, "MIN_PAUSE", 3600.0)
    dead = Session(tmp_path)
    dead.files.open(path, POINT)
    dead.desk.edit(0, 2, 2, "3")
    dead.files.close()
    if has_changed:
        path.write_bytes(RAW + b"y;\r\n")
    session = Session(tmp_path)
    [lost] = session.files.files().lost
    view = session.files.recover(lost.key)
    assert view.text == TextView(";", ".", "cp1252") and view.state.unsaved
    assert session.shown(2, 2) == "3,00"
    if has_changed:
        with pytest.raises(WorkbookFileError, match="cambió en el disco"):
            session.desk.save(0)
        assert path.read_bytes() == RAW + b"y;\r\n"
    else:
        session.desk.save(0)
        assert path.read_bytes() == RAW.replace(b"1.50", b"3.00")
    session.files.close()


def test_a_csv_that_cannot_be_read_leaves_the_open_book(session, path, tmp_path) -> None:
    session.files.open(path)
    bad = tmp_path / "mal.csv"
    bad.write_bytes(b"\xff\xfea")
    with pytest.raises(WorkbookFileError, match=r"mal\.csv"):
        session.files.open(bad)
    assert session.desk.current().name == "datos.csv"
