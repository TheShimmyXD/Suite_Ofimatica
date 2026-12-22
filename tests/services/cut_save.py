"""
Guarda un libro y muere en el punto pedido, como en un apagón. Lo lanza test_safe_save.py.

Uso: python -m tests.services.cut_save <libro> <punto>
"""

from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

from app.workbooks import open_workbook

# Con respaldo hay dos escrituras: la primera es el respaldo y la segunda, el libro.
POINTS = {
    "backup_written": ("fsync", 1),
    "backup_ready": ("replace", 1),
    "book_written": ("fsync", 3),
    "book_ready": ("replace", 2),
}


def die() -> None:
    """Muere sin cerrar archivos ni pasar por ningún except o finally."""
    os.kill(os.getpid(), signal.SIGKILL)


def die_at_call(name: str, number: int) -> None:
    """La llamada número number a os.<name> mata el proceso en vez de hacerse."""
    real, calls = getattr(os, name), 0

    def counted(*args):
        nonlocal calls
        calls += 1
        if calls == number:
            die()
        return real(*args)

    setattr(os, name, counted)


def die_while_writing(size: int) -> None:
    """El sistema mata el proceso en cuanto un archivo suyo pasa de size bytes."""
    import resource

    signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))


def main(path: Path, point: str) -> None:
    book = open_workbook(path)
    book.set_cell(0, 40, 1, "nuevo")
    if point == "half_backup":
        die_while_writing(path.stat().st_size // 2)
    elif point == "half_book":
        # Un primer guardado deja hecho el respaldo; el segundo solo escribe el libro.
        book.save()
        book.set_cell(0, 41, 1, "otro")
        die_while_writing(path.stat().st_size // 2)
    else:
        die_at_call(*POINTS[point])
    book.save()


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
