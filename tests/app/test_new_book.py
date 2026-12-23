"""El libro nuevo: sin archivo hasta Guardar como, y recuperable como cualquier otro."""

from __future__ import annotations

import shutil

import pytest

from app.desk import DeskError
from app.workbooks import open_workbook
from paths import FIXTURES_DIR
from tests.app.test_file_desk import Session, crash


@pytest.fixture
def start(tmp_path, monkeypatch):
    """Abre sesiones con la misma carpeta de datos. La carpeta de trabajo debe quedar limpia."""
    work = tmp_path / "trabajo"
    work.mkdir()
    monkeypatch.chdir(work)
    opened: list[Session] = []

    def make() -> Session:
        opened.append(Session(tmp_path))
        return opened[-1]

    yield make
    for session in opened:
        session.files.close()
    assert list(work.iterdir()) == []


def test_each_new_book_has_its_name_and_nothing_to_save(start):
    session = start()
    first = session.files.new()
    assert (first.name, first.path, first.is_new) == ("Libro1", "Libro1.xlsx", True)
    assert not first.state.unsaved
    assert [tab.name for tab in first.tabs] == ["Hoja1"]
    assert session.files.new().name == "Libro2"
    assert session.files.files().recent == []


def test_saving_asks_for_a_name_first(start, tmp_path):
    session = start()
    session.files.new()
    session.write("=1+1")
    with pytest.raises(DeskError, match="Guardar como"):
        session.desk.save()
    view = session.files.save_as(tmp_path / "presupuesto")
    assert (view.name, view.is_new, view.state.unsaved) == ("presupuesto.xlsx", False, False)
    session.write("otro")
    session.desk.save()
    assert open_workbook(tmp_path / "presupuesto.xlsx").sheet(0).cell(9, 1).value == "otro"
    assert [item.name for item in session.files.files().recent] == ["presupuesto.xlsx"]


def test_an_untouched_new_book_can_be_saved(start, tmp_path):
    session = start()
    session.files.new()
    session.files.save_as(tmp_path / "vacio.xlsx")
    assert open_workbook(tmp_path / "vacio.xlsx").info.sheets[0].name == "Hoja1"


def test_a_new_book_has_no_backup(start, tmp_path, monkeypatch):
    session = start()
    session.files.new()
    # Aunque en la carpeta de trabajo haya un respaldo con ese nombre: es de otro libro.
    other = tmp_path / "otra"
    other.mkdir()
    shutil.copyfile(FIXTURES_DIR / "cells.xlsx", other / "Libro1.respaldo.xlsx")
    with monkeypatch.context() as moved:
        moved.chdir(other)
        assert session.desk.backup() is None
        with pytest.raises(DeskError, match="aún no tiene respaldo"):
            session.desk.restore_backup(0)


def test_a_lost_new_book_comes_back_as_new(start, tmp_path):
    first = start()
    first.files.new()
    first.write("sin guardar")
    crash(first)
    second = start()
    (lost,) = second.files.files().lost
    assert (lost.name, lost.folder) == ("Libro1", "")
    view = second.files.recover(lost.key)
    assert (view.name, view.is_new, view.state.unsaved) == ("Libro1", True, True)
    assert second.shown() == "sin guardar"
    # La lista calla lo que no existe: se mira que ni siquiera se anote.
    assert not (tmp_path / "datos" / "recientes.json").exists()
    # El siguiente no se llama igual que el que se deja.
    assert second.files.new().name == "Libro2"


def test_opening_and_structure_changes_keep_track(start, tmp_path):
    session = start()
    session.files.new()
    session.desk.add_sheet(0)
    current = session.desk.current()
    assert current.is_new and len(current.tabs) == 2
    book = shutil.copyfile(FIXTURES_DIR / "cells.xlsx", tmp_path / "libro.xlsx")
    assert not session.files.open(book).is_new
