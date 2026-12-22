"""Buscar y abrir la ventana compilada."""

from __future__ import annotations

import sys

import pytest

from services.desktop.window import WindowError, open_window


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
