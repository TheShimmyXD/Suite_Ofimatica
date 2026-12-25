"""La API como la lanza la ventana: anuncia su puerto y se apaga cuando ella se cierra."""

from __future__ import annotations

import os
import subprocess
import sys

from entrypoints.api.run import NAMES
from paths import API_SESSION_JSON, ROOT


def test_process_ends_when_the_window_closes(tmp_path):
    environ = {
        **os.environ,
        NAMES.watch_stdin_env: "1",
        NAMES.token_env: "secret",
        "XDG_DATA_HOME": str(tmp_path),
        "LOCALAPPDATA": str(tmp_path),
    }
    process = subprocess.Popen(
        [sys.executable, "main.py", "api"],
        cwd=ROOT,
        env=environ,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        line = process.stdout.readline()
        assert line.startswith(NAMES.port_prefix)
        assert API_SESSION_JSON.is_file()
        process.stdin.close()
        # Tarda 0,3 s; el margen es para un equipo cargado.
        assert process.wait(timeout=60) == 0
        assert not API_SESSION_JSON.exists()
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()
