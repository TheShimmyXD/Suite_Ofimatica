from __future__ import annotations

import pytest

from main import main, read_version
from paths import FIXTURES_DIR


def test_version_flag_prints_project_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"suite-ofimatica {read_version()}"


def test_copy_order_reports_the_parts(tmp_path, capsys):
    target = tmp_path / "copy.xlsx"
    assert main(["copiar", str(FIXTURES_DIR / "cells.xlsx"), str(target)]) == 0
    assert target.is_file()
    assert "partes copiadas sin cambios" in capsys.readouterr().out


def test_copy_order_explains_a_bad_file(tmp_path, capsys):
    source = tmp_path / "page.xlsm"
    source.write_bytes(b"<HTML><HEAD></HEAD></HTML>")
    assert main(["copiar", str(source), str(tmp_path / "copy.xlsm")]) == 1
    assert "página web" in capsys.readouterr().err
