"""Guardar sobre el mismo archivo: pase lo que pase, en el disco queda un libro entero."""

from __future__ import annotations

import errno
import os
import shutil
import signal
import subprocess
import sys

import pytest

from app.workbooks import WorkbookFileError, open_workbook
from paths import FIXTURES_DIR, ROOT
from services.files import safe_write
from services.files.workbook_files import backup_path
from tests.app.test_workbooks import BOOKS
from tests.services.cut_save import POINTS

only_posix = pytest.mark.skipif(os.name == "nt", reason="usa señales de POSIX")


@pytest.fixture
def path(tmp_path):
    return shutil.copyfile(FIXTURES_DIR / "cells.xlsx", tmp_path / "book.xlsx")


def edited(path):
    book = open_workbook(path)
    book.set_cell(0, 40, 1, "nuevo")
    return book


def names(folder) -> set[str]:
    return {item.name for item in folder.iterdir()}


@only_posix
@pytest.mark.parametrize("point", [*POINTS, "half_backup"])
def test_cut_leaves_the_original_intact(path, point):
    before = path.read_bytes()
    order = [sys.executable, "-m", "tests.services.cut_save", str(path), point]
    result = subprocess.run(order, cwd=ROOT, capture_output=True, check=False)
    killed_by = signal.SIGXFSZ if point == "half_backup" else signal.SIGKILL
    assert result.returncode == -killed_by, result.stderr.decode()
    assert path.read_bytes() == before
    # El respaldo no existe todavía o ya está entero.
    backup = backup_path(path)
    assert backup.exists() == (point in {"book_written", "book_ready"})
    assert not backup.exists() or backup.read_bytes() == before


@only_posix
def test_cut_while_writing_keeps_the_last_save(path):
    before = path.read_bytes()
    order = [sys.executable, "-m", "tests.services.cut_save", str(path), "half_book"]
    result = subprocess.run(order, cwd=ROOT, capture_output=True, check=False)
    assert result.returncode == -signal.SIGXFSZ, result.stderr.decode()
    sheet = open_workbook(path).sheet(0)
    assert sheet.cell(40, 1).value == "nuevo"
    assert sheet.cell(41, 1) is None
    assert backup_path(path).read_bytes() == before
    # Prueba que el corte fue a mitad de la escritura y no antes.
    (draft,) = path.parent.glob(".guardando-*")
    assert 0 < draft.stat().st_size < path.stat().st_size


@pytest.mark.parametrize("source", BOOKS)
def test_save_writes_the_same_as_a_new_file(source, tmp_path):
    path = tmp_path / f"book{source.suffix}"
    path.write_bytes(source.read_bytes())
    edited(source).save_as(tmp_path / "new.xlsx")
    edited(path).save()
    same = path.read_bytes() == (tmp_path / "new.xlsx").read_bytes()
    assert same, "guardar encima no da lo mismo que guardar en un archivo nuevo"
    kept = backup_path(path).read_bytes() == source.read_bytes()
    assert kept, "el respaldo no es el libro de antes"
    assert len(names(tmp_path)) == 3


def test_backup_keeps_the_book_as_it_was_opened(path):
    before = path.read_bytes()
    book = edited(path)
    book.save()
    book.set_cell(0, 41, 1, "otro")
    book.save()
    assert open_workbook(path).sheet(0).cell(41, 1).value == "otro"
    assert backup_path(path).read_bytes() == before
    assert names(path.parent) == {"book.xlsx", "book.respaldo.xlsx"}


def test_save_without_changes_does_not_touch_the_disk(path):
    stamp = path.stat().st_mtime_ns
    open_workbook(path).save()
    assert path.stat().st_mtime_ns == stamp
    assert names(path.parent) == {"book.xlsx"}


def test_book_changed_by_another_program_is_not_replaced(path):
    book = edited(path)
    shutil.copyfile(FIXTURES_DIR / "comments.xlsx", path)
    theirs = path.read_bytes()
    with pytest.raises(WorkbookFileError, match="cambió en el disco"):
        book.save()
    assert path.read_bytes() == theirs
    assert names(path.parent) == {"book.xlsx"}
    assert book.has_changes


def test_missing_book_is_explained(path):
    book = edited(path)
    path.unlink()
    with pytest.raises(WorkbookFileError, match="ya no está"):
        book.save()


def test_read_only_book_is_not_replaced(path):
    book = edited(path)
    path.chmod(0o444)
    with pytest.raises(WorkbookFileError, match="solo lectura"):
        book.save()
    assert names(path.parent) == {"book.xlsx"}


@pytest.mark.parametrize(
    ("code", "message"), [(errno.ENOSPC, "No se pudo guardar"), (errno.EACCES, "otro programa")]
)
def test_failed_save_can_be_repeated(path, monkeypatch, code, message):
    before = path.read_bytes()
    book = edited(path)
    with monkeypatch.context() as patch:

        def fail(*args):
            raise OSError(code, os.strerror(code))

        patch.setattr(safe_write.os, "replace", fail)
        with pytest.raises(WorkbookFileError, match=message):
            book.save()
    assert path.read_bytes() == before
    assert names(path.parent) == {"book.xlsx"}
    book.save()
    assert open_workbook(path).sheet(0).cell(40, 1).value == "nuevo"


def test_draft_damaged_by_the_disk_is_discarded(path):
    def reject(written: bytes) -> None:
        raise ValueError

    before = path.read_bytes()
    with pytest.raises(ValueError):
        safe_write.replace_file(path, b"x", reject)
    assert path.read_bytes() == before
    assert names(path.parent) == {"book.xlsx"}


@only_posix
def test_link_and_permissions_survive(path):
    path.chmod(0o640)
    link = path.with_name("link.xlsx")
    link.symlink_to(path)
    edited(link).save()
    assert link.is_symlink()
    assert path.stat().st_mode & 0o777 == 0o640
    assert open_workbook(path).sheet(0).cell(40, 1).value == "nuevo"


def test_save_as_moves_the_book_to_the_new_file(path):
    before = path.read_bytes()
    book = edited(path)
    target = path.with_name("other.xlsx")
    book.save_as(target)
    book.set_cell(0, 41, 1, "otro")
    book.save()
    assert path.read_bytes() == before
    assert open_workbook(target).sheet(0).cell(41, 1).value == "otro"
    assert backup_path(target).exists()
