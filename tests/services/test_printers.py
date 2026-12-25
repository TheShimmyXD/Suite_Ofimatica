"""Las impresoras, con un CUPS de mentira: ninguna prueba imprime."""

from __future__ import annotations

import pytest

from services.printing import printers
from services.printing.printers import Printer, PrinterError, find_printers, send_to_printer

LPSTAT = """#!/bin/sh
[ "$LC_ALL" = C ] || exit 1
case "$1" in
-e) echo EPSON; echo HP; echo Vieja;;
-d) echo "system default destination: HP";;
-p) echo "printer EPSON is idle.  enabled since today"
    echo "printer HP now printing HP-1.  enabled since today"
    echo "printer Vieja disabled since today -"
    printf '\\tUnplugged or turned off\\n';;
esac
"""


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """Una carpeta que va antes que la del sistema: lp nunca es el de verdad."""
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    put(tmp_path, "lpstat", LPSTAT)
    put(tmp_path, "lp", '#!/bin/sh\necho "$@" > "$0.said"\ncat > "$0.pdf"\n')
    return tmp_path


def put(folder, name, text):
    path = folder / name
    path.write_text(text, "utf-8")
    path.chmod(0o755)


def test_each_printer_with_its_state(folder):
    assert find_printers() == [
        Printer("EPSON", True, False),
        Printer("HP", True, True),
        Printer("Vieja", False, False),
    ]


def test_without_a_printing_system_there_are_none(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert find_printers() == []
    with pytest.raises(PrinterError, match="falta CUPS"):
        send_to_printer(b"%PDF", "HP", 1, "libro", 9)


def test_a_server_that_hangs_does_not_stop_the_window(folder, monkeypatch):
    put(folder, "lpstat", "#!/bin/sh\nexec sleep 5\n")
    monkeypatch.setattr(printers, "_ASK_S", 0.05)
    assert find_printers() == []


@pytest.mark.parametrize(
    ("paper", "media"), [(9, "-o media=iso_a4_210x297mm "), (999, ""), (None, "")]
)
def test_the_order_and_the_file(folder, paper, media):
    send_to_printer(b"%PDF-1.4 x", "HP", 2, "Mi libro", paper)
    assert (folder / "lp.said").read_text() == f"-d HP -n 2 -t Mi libro {media}-\n"
    assert (folder / "lp.pdf").read_bytes() == b"%PDF-1.4 x"


def test_what_the_system_says_when_it_fails(folder):
    put(folder, "lp", '#!/bin/sh\necho "lp: The printer does not exist." >&2\nexit 1\n')
    with pytest.raises(PrinterError, match=r"en HP: The printer does not exist\."):
        send_to_printer(b"%PDF", "HP", 1, "libro", 9)
