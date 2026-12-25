"""Copias de recuperación y recientes: qué se ofrece, qué se borra y qué pasa si se dañan."""

from __future__ import annotations

import os
import shutil
import time
from datetime import datetime
from pathlib import Path

import pytest

from paths import FIXTURES_DIR
from services.delimited.encoding import Encoding
from services.delimited.text_files import TextFormat
from services.files.recent_files import MAX_RECENT, RecentFiles
from services.files.recovery_store import CopyDetails, RecoveryStore
from services.files.workbook_files import WorkbookFileError

RAW = (FIXTURES_DIR / "cells.xlsx").read_bytes()
DETAILS = CopyDetails("/datos/libro.xlsx", "huella")


def lost_folder(root: Path) -> Path:
    """La carpeta de una sesión que murió con una copia."""
    store = RecoveryStore(root)
    store.write(RAW, DETAILS)
    store.close()
    (folder,) = root.iterdir()
    return folder


def test_a_copy_is_offered_only_when_its_session_is_gone(tmp_path):
    living, other = RecoveryStore(tmp_path), RecoveryStore(tmp_path)
    living.write(RAW, DETAILS)
    assert other.lost() == []
    (folder,) = tmp_path.iterdir()
    for order in (other.read, other.discard):
        with pytest.raises(WorkbookFileError, match="ya no está"):
            order(folder.name)
    living.close()
    (found,) = other.lost()
    assert (found.key, found.details) == (folder.name, DETAILS)
    assert other.read(found.key)[1] == DETAILS
    other.discard(found.key)
    assert other.lost() == [] and not folder.exists()


def test_a_cleared_copy_leaves_nothing(tmp_path):
    store = RecoveryStore(tmp_path)
    store.write(RAW, DETAILS)
    store.clear()
    store.close()
    assert list(tmp_path.iterdir()) == []


def test_copy_survives_if_its_folder_was_deleted(tmp_path):
    store = RecoveryStore(tmp_path)
    store.write(RAW, DETAILS)
    (folder,) = tmp_path.iterdir()
    shutil.rmtree(folder)
    store.write(RAW, DETAILS)
    store.close()
    assert len(RecoveryStore(tmp_path).lost()) == 1


def test_a_copy_that_cannot_be_read_is_never_deleted(tmp_path):
    folder = lost_folder(tmp_path)
    (folder / "datos.json").write_text("{")
    os.utime(folder, (0, 0))
    assert RecoveryStore(tmp_path).lost() == []
    assert (folder / "copia.xlsx").read_bytes() == RAW


def test_only_old_empty_folders_are_cleaned(tmp_path):
    new, old = tmp_path / "sesion-a", tmp_path / "sesion-b"
    new.mkdir()
    old.mkdir()
    (old / "candado").touch()
    os.utime(old, (time.time() - 7200,) * 2)
    assert RecoveryStore(tmp_path).lost() == []
    assert new.exists() and not old.exists()


@pytest.mark.parametrize("key", ["../fuera", "", ".", "sesion-no"])
def test_a_key_cannot_leave_the_folder(tmp_path, key):
    outside = tmp_path / "fuera"
    shutil.copytree(lost_folder(tmp_path / "copias"), outside)
    with pytest.raises(WorkbookFileError):
        RecoveryStore(tmp_path / "copias").discard(key)
    assert (outside / "copia.xlsx").exists()


def test_recent_files_are_unique_and_newest_first(tmp_path):
    recent = RecentFiles(tmp_path / "datos" / "recientes.json")
    assert recent.read() == []
    for number in range(MAX_RECENT + 3):
        recent.add(Path(f"/libros/{number}.xlsx"), datetime(2026, 1, 1, 0, number))
    recent.add(Path("/libros/9.xlsx"), datetime(2026, 1, 2))
    paths = [item.path for item in recent.read()]
    assert len(paths) == len(set(paths)) == MAX_RECENT
    assert paths[:2] == ["/libros/9.xlsx", f"/libros/{MAX_RECENT + 2}.xlsx"]


@pytest.mark.parametrize("text", ["", "{", "[1]", '[{"path": "a"}]', "null"])
def test_a_damaged_recent_list_is_empty_and_usable(tmp_path, text):
    path = tmp_path / "recientes.json"
    path.write_text(text)
    recent = RecentFiles(path)
    assert recent.read() == []
    recent.add(Path("/a.xlsx"), datetime(2026, 1, 1))
    assert len(recent.read()) == 1


def test_a_copy_remembers_how_its_csv_is_written() -> None:
    text = TextFormat("\t", ".", Encoding.UTF16)
    details = CopyDetails("/datos/a.csv", "huella", text)
    assert CopyDetails.from_json(details.to_json()) == details
    # Las copias de antes no lo decían.
    assert CopyDetails.from_json('{"path": "a", "disk": "b"}') == CopyDetails("a", "b")
