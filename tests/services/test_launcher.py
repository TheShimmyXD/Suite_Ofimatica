"""El acceso en el menú de aplicaciones."""

from __future__ import annotations

from pathlib import Path

from paths import ROOT
from services.desktop.launcher import desktop_entry, install_launcher


def lines_of(text: str) -> dict[str, str]:
    return dict(line.split("=", 1) for line in text.splitlines()[1:])


def test_the_entry_opens_the_window_with_the_chosen_file():
    entry = lines_of(desktop_entry(Path("/x/Suite"), Path("/x/Suite/.venv/bin/python"), Path("/i")))
    assert entry["Exec"] == '"/x/Suite/.venv/bin/python" "/x/Suite/main.py" ventana %f'
    assert entry["MimeType"].endswith("text/csv;")


def test_a_folder_with_spaces_and_signs_is_escaped():
    entry = lines_of(desktop_entry(Path("/mis cosas/50%$"), Path("/py"), Path("/i")))
    assert entry["Exec"] == r'"/py" "/mis cosas/50%%\\$/main.py" ventana %f'


def test_it_is_written_with_its_icon(tmp_path):
    path = install_launcher(ROOT, Path("/py"), tmp_path)
    entry = lines_of(path.read_text(encoding="utf-8"))
    assert path == tmp_path / "applications" / "suite-ofimatica.desktop"
    assert Path(entry["Icon"]).read_bytes().startswith(b"\x89PNG")
