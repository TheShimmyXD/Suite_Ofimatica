"""Guardar como, recuperar lo que no se guardó y volver al respaldo."""

from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path

import pytest

from app import recovery
from app.desk import DeskError, WorkbookDesk
from app.file_desk import FileDesk
from app.workbooks import WorkbookFileError, open_workbook
from domain.sheets.references import Area
from domain.sheets.shifting import Shift
from paths import FIXTURES_DIR
from services.files.workbook_files import backup_path, read_workbook

LONG = 3600.0


class Session:
    """Una ventana de la suite, con su carpeta de datos."""

    def __init__(self, folder: Path) -> None:
        self.desk = WorkbookDesk()
        self.files = FileDesk(self.desk, folder / "datos")

    def shown(self, reference: str = "A9") -> str:
        cells = self.desk.cells(0, Area.parse(f"{reference}:{reference}"))
        return cells[0].text if cells else ""

    def write(self, text: str) -> None:
        self.desk.edit(0, 9, 1, text)


@pytest.fixture
def book(tmp_path) -> Path:
    return shutil.copyfile(FIXTURES_DIR / "cells.xlsx", tmp_path / "libro.xlsx")


@pytest.fixture
def start(tmp_path):
    """Abre sesiones que comparten la carpeta de datos, y las cierra al terminar."""
    opened: list[Session] = []

    def make() -> Session:
        opened.append(Session(tmp_path))
        return opened[-1]

    yield make
    for session in opened:
        session.files.close()


@pytest.fixture
def no_timer(monkeypatch):
    """La copia solo se escribe al cerrar o al pedirla."""
    monkeypatch.setattr(recovery, "MIN_PAUSE", LONG)
    monkeypatch.setattr(recovery, "MAX_WAIT", LONG)


def wait_for(check, seconds: float = 5.0):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if found := check():
            return found
        time.sleep(0.01)
    raise AssertionError("no llegó a tiempo")


def crash(session: Session) -> None:
    """La ventana desaparece sin preguntar; el proceso alcanza a cerrar."""
    session.files.close()


def test_what_was_typed_is_offered_and_the_original_is_intact(start, book):
    before, first = book.read_bytes(), start()
    first.files.open(book)
    first.write("sin guardar")
    crash(first)
    second = start()
    (lost,) = second.files.files().lost
    assert (lost.name, lost.folder) == ("libro.xlsx", str(book.parent))
    view = second.files.recover(lost.key)
    assert view.path == str(book) and view.state.unsaved
    assert second.shown() == "sin guardar"
    assert second.files.files().lost == []
    assert book.read_bytes() == before
    second.desk.save()
    assert open_workbook(book).sheet(0).cell(9, 1).value == "sin guardar"
    assert backup_path(book).read_bytes() == before


def test_the_copy_is_written_soon_without_closing(start, book, tmp_path):
    session = start()
    session.files.open(book)
    session.write("pronto")
    copy = wait_for(lambda: list((tmp_path / "datos" / "recuperacion").glob("*/copia.xlsx")))[0]
    assert open_workbook(copy).sheet(0).cell(9, 1).value == "pronto"
    assert start().files.files().lost == [], "la sesión sigue viva"


def test_a_recovered_book_survives_a_second_crash(start, book, no_timer):
    first = start()
    first.files.open(book)
    first.write("dos veces")
    crash(first)
    second = start()
    second.files.recover(second.files.files().lost[0].key)
    crash(second)
    third = start()
    (lost,) = third.files.files().lost
    third.files.recover(lost.key)
    assert third.shown() == "dos veces"


@pytest.mark.parametrize("leave", ["save", "undo", "discard", "open", "save_as"])
def test_nothing_is_offered_when_there_is_nothing_to_recover(start, book, tmp_path, leave):
    session = start()
    session.files.open(book)
    session.write("algo")
    wait_for(lambda: list((tmp_path / "datos" / "recuperacion").glob("*/copia.xlsx")))
    if leave == "save":
        session.desk.save()
    elif leave == "undo":
        session.desk.undo()
    elif leave == "discard":
        session.files.discard_changes()
    elif leave == "open":
        session.files.open(FIXTURES_DIR / "styles.xlsx")
    else:
        session.files.save_as(tmp_path / "otro.xlsx")
    crash(session)
    assert start().files.files().lost == []


def test_a_copy_half_done_when_saving_is_not_written(start, book, monkeypatch):
    """Se guarda mientras el otro hilo comprime la copia: esa copia ya no sirve."""
    session = start()
    session.files.open(book)
    compressing, go_on = threading.Event(), threading.Event()
    real = recovery.CopyDetails

    def slow(*args):
        compressing.set()
        go_on.wait(5)
        return real(*args)

    monkeypatch.setattr(recovery, "CopyDetails", slow)
    session.write("guardado")
    assert compressing.wait(5)
    session.desk.save()
    go_on.set()
    crash(session)
    assert start().files.files().lost == []


@pytest.mark.parametrize("change", ["edited", "deleted"])
def test_recovered_book_never_overwrites_a_file_that_changed(start, book, tmp_path, change):
    first = start()
    first.files.open(book)
    first.write("mío")
    crash(first)
    if change == "edited":
        shutil.copyfile(FIXTURES_DIR / "styles.xlsx", book)
    else:
        book.unlink()
    second = start()
    second.files.recover(second.files.files().lost[0].key)
    with pytest.raises(WorkbookFileError, match="con otro nombre"):
        second.desk.save()
    second.files.save_as(tmp_path / "rescate.xlsx")
    assert open_workbook(tmp_path / "rescate.xlsx").sheet(0).cell(9, 1).value == "mío"


def test_structure_changes_are_recovered_too(start, book, no_timer):
    first = start()
    first.files.open(book)
    title = first.shown("A1")
    first.desk.change_lines(0, Shift(first=1, count=2, by_columns=False, deletes=False))
    crash(first)
    second = start()
    second.files.recover(second.files.files().lost[0].key)
    assert title and second.shown("A3") == title


def test_save_as_moves_the_open_book(start, book, tmp_path):
    before, session = book.read_bytes(), start()
    session.files.open(book)
    session.write("nuevo")
    view = session.files.save_as(tmp_path / "copia")
    assert (view.name, view.state.unsaved) == ("copia.xlsx", False)
    assert book.read_bytes() == before
    session.desk.undo()
    session.desk.save()
    assert open_workbook(tmp_path / "copia.xlsx").sheet(0).cell(9, 1).value is None
    assert [item.name for item in session.files.files().recent] == ["copia.xlsx", "libro.xlsx"]


def test_save_as_over_another_book_keeps_a_backup_of_it(start, book, tmp_path):
    other = shutil.copyfile(FIXTURES_DIR / "styles.xlsx", tmp_path / "otro.xlsx")
    old, session = other.read_bytes(), start()
    session.files.open(book)
    session.write("encima")
    session.files.save_as(other)
    assert open_workbook(other).sheet(0).cell(9, 1).value == "encima"
    assert backup_path(other).read_bytes() == old


def test_save_as_never_overwrites_what_nobody_accepted(start, book, tmp_path):
    other = shutil.copyfile(FIXTURES_DIR / "styles.xlsx", tmp_path / "otro.xlsx")
    old, session = other.read_bytes(), start()
    session.files.open(book)
    with pytest.raises(WorkbookFileError, match="Ya existe otro.xlsx"):
        session.files.save_as(tmp_path / "otro")
    with pytest.raises(WorkbookFileError, match="no tiene macros"):
        session.files.save_as(tmp_path / "otro.xlsm")
    assert other.read_bytes() == old
    assert session.desk.current().path == str(book)


def test_save_as_on_the_same_file_is_a_normal_save(start, book):
    before, session = book.read_bytes(), start()
    session.files.open(book)
    session.write("mismo")
    session.files.save_as(book)
    assert open_workbook(book).sheet(0).cell(9, 1).value == "mismo"
    assert backup_path(book).read_bytes() == before


def test_restoring_the_backup_changes_the_disk_only_when_saving(start, book):
    session = start()
    session.files.open(book)
    assert session.desk.backup() is None
    session.write("nuevo")
    session.desk.save()
    saved = book.read_bytes()
    assert session.desk.backup().name == "libro.respaldo.xlsx"
    edited = session.desk.restore_backup(0)
    assert edited.state.unsaved and edited.state.can_undo and edited.book is not None
    assert session.shown() == ""
    assert book.read_bytes() == saved
    session.desk.undo()
    assert session.shown() == "nuevo"
    session.desk.redo()
    session.desk.save()
    assert session.shown() == ""
    # Lo reemplazado queda de respaldo: también se puede volver a ello.
    assert backup_path(book).read_bytes() == saved
    session.desk.restore_backup(0)
    assert session.shown() == "nuevo"


def test_restoring_leaves_the_sheets_of_the_backup(start, book):
    session = start()
    session.files.open(book)
    session.write("x")
    session.desk.save()
    session.desk.add_sheet(1)
    session.desk.add_sheet(1)
    assert session.desk.restore_backup(2).sheet == 0
    assert len(session.desk.current().tabs) == len(read_sheets(backup_path(book)))


def read_sheets(path: Path) -> list:
    return list(open_workbook(path).info.sheets)


def test_without_a_backup_there_is_nothing_to_restore(start, book):
    session = start()
    session.files.open(book)
    with pytest.raises(WorkbookFileError, match="No existe"):
        session.desk.restore_backup(0)
    with pytest.raises(DeskError):
        session.desk.restore_backup(7)


def test_recent_books_that_are_gone_are_not_shown(start, book, tmp_path):
    session = start()
    session.files.open(book)
    session.files.save_as(tmp_path / "otro.xlsx")
    book.unlink()
    assert [item.name for item in session.files.files().recent] == ["otro.xlsx"]


def test_digest_matches_equality(book):
    package = read_workbook(book)
    assert package.digest() == read_workbook(book).digest()
    assert package.digest() != read_workbook(FIXTURES_DIR / "styles.xlsx").digest()


def test_a_copy_is_kept_until_this_session_has_its_own(start, book, monkeypatch, no_timer):
    first = start()
    first.files.open(book)
    first.write("disco lleno")
    crash(first)
    second = start()
    (lost,) = second.files.files().lost

    def full(*_args):
        raise OSError(28, "No queda espacio en el dispositivo")

    monkeypatch.setattr(second.files._store, "write", full)
    second.files.recover(lost.key)
    assert second.shown() == "disco lleno"
    assert second.files.files().lost == [lost]


@pytest.mark.skipif(os.name != "nt" and os.geteuid() == 0, reason="root escribe en todo")
def test_save_as_respects_a_read_only_book(start, book, tmp_path):
    other = shutil.copyfile(FIXTURES_DIR / "styles.xlsx", tmp_path / "otro.xlsx")
    old, session = other.read_bytes(), start()
    other.chmod(0o444)
    session.files.open(book)
    with pytest.raises(WorkbookFileError, match="solo lectura"):
        session.files.save_as(other)
    assert other.read_bytes() == old


@pytest.mark.parametrize("without_file", ["new", "deleted"])
def test_a_book_without_file_can_replace_another_one(start, book, tmp_path, without_file):
    target = shutil.copyfile(FIXTURES_DIR / "cells.xlsx", tmp_path / "viejo.xlsx")
    session = start()
    if without_file == "new":
        session.files.new()
    else:
        session.files.open(book)
        book.unlink()
    session.write("encima")
    session.files.save_as(target)
    assert open_workbook(target).sheet(0).cell(9, 1).value == "encima"
