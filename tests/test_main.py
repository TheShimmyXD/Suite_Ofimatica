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


def test_view_order_prints_the_range(capsys):
    assert main(["ver", str(FIXTURES_DIR / "cells.xlsx"), "--rango", "A1:C3"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith("A1:C3")
    assert len(lines) == 4


def test_view_order_rejects_a_missing_sheet(capsys):
    assert main(["ver", str(FIXTURES_DIR / "cells.xlsx"), "--hoja", "99"]) == 1
    assert "hojas" in capsys.readouterr().err


def test_formulas_order_lists_the_reasons(capsys):
    assert main(["formulas", str(FIXTURES_DIR / "formulas.xlsx")]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "12 fórmulas cargadas, 4 sin calcular"
    assert lines[1].split("\t") == ["  2", "función sin soporte CUBEVALUE"]
