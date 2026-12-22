from __future__ import annotations

import pytest

from main import main, read_version


def test_version_flag_prints_project_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"suite-ofimatica {read_version()}"
