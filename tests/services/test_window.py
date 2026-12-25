"""Buscar y abrir la ventana compilada."""

from __future__ import annotations

import sys

import pytest

from services.desktop.window import BINARY, WindowError, open_window, window_binary

NAME = f"{BINARY}.exe" if sys.platform == "win32" else BINARY


def touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return path.resolve()


def test_the_window_just_built_goes_before_the_installed_copy(tmp_path):
    release = tmp_path / "desktop" / "src-tauri" / "target" / "release"
    assert window_binary(tmp_path) == (release / NAME).resolve()
    installed = touch(tmp_path / "desktop" / "bin" / NAME)
    assert window_binary(tmp_path) == installed
    built = touch(release / NAME)
    assert window_binary(tmp_path) == built


def test_the_build_folder_can_be_shared(tmp_path):
    config = touch(tmp_path / "suite" / "desktop" / "src-tauri" / ".cargo" / "config.toml")
    config.write_text('[build]\ntarget-dir = "../../../shared"\n')
    built = touch(tmp_path / "shared" / "release" / NAME)
    assert window_binary(tmp_path / "suite") == built


def test_missing_window_says_how_to_build_it(tmp_path):
    with pytest.raises(WindowError, match="npm run tauri build"):
        open_window(tmp_path / "missing", tmp_path)


@pytest.mark.skipif(sys.platform == "win32", reason="el programa de prueba es un script de sh")
def test_book_reaches_the_window_with_its_full_path(tmp_path, monkeypatch):
    binary = tmp_path / "window"
    binary.write_text('#!/bin/sh\nprintf "%s" "$1" > received\nexit 3\n')
    binary.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    book = tmp_path / "book.xlsx"
    assert open_window(binary, tmp_path, book.relative_to(tmp_path)) == 3
    assert (tmp_path / "received").read_text() == str(book)
