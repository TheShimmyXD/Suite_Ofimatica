"""Reemplaza un archivo de una sola vez: queda el de antes o el nuevo, nunca uno a medias."""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path


def replace_file(path: Path, raw: bytes, check: Callable[[bytes], None]) -> None:
    """
    Escribe en un temporal de la misma carpeta, lo relee, lo pasa por check y lo pone en path.

    Si check o el disco fallan, path no cambia y el temporal se borra. Si el proceso muere,
    path tampoco cambia, pero el temporal queda en la carpeta.
    """
    # Termina como el archivo real para que .gitignore también lo cubra.
    handle, name = tempfile.mkstemp(prefix=".guardando-", suffix=path.suffix, dir=path.parent)
    draft = Path(name)
    try:
        with os.fdopen(handle, "wb") as target:
            target.write(raw)
            target.flush()
            os.fsync(target.fileno())
        check(draft.read_bytes())
        if path.exists():
            # mkstemp lo crea solo para el usuario; se le devuelven los permisos que tenía.
            shutil.copymode(path, draft)
        os.replace(draft, path)
    except BaseException:
        draft.unlink(missing_ok=True)
        raise
    _sync_folder(path.parent)


def _sync_folder(folder: Path) -> None:
    """Asienta el cambio de nombre en el disco. Windows no deja abrir una carpeta para esto."""
    if os.name == "nt":
        return
    handle = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(handle)
    except OSError:
        # Algunos discos de red no lo admiten; el reemplazo ya está hecho.
        pass
    finally:
        os.close(handle)
