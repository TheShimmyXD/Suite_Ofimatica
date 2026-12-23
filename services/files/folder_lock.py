"""Un candado que dice si el proceso dueño de una carpeta sigue vivo: al morir, se suelta solo."""

from __future__ import annotations

import os
from pathlib import Path

LOCK_NAME = "candado"


class FolderLock:
    """Lo tiene un solo proceso a la vez; ni siquiera el mismo lo puede tomar dos veces."""

    def __init__(self, handle: int) -> None:
        self._handle = handle

    @classmethod
    def take(cls, folder: Path) -> FolderLock | None:
        """None si lo tiene otro. OSError si la carpeta no existe o no deja escribir."""
        handle = os.open(folder / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _lock(handle)
        except OSError:
            os.close(handle)
            return None
        return cls(handle)

    def release(self) -> None:
        os.close(self._handle)


if os.name == "nt":
    import msvcrt

    def _lock(handle: int) -> None:
        msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)

else:
    import fcntl

    def _lock(handle: int) -> None:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
