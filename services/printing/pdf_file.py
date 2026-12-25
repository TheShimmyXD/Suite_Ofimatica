"""Pone el PDF en el disco, entero o nada."""

from __future__ import annotations

from pathlib import Path

from services.files.safe_write import replace_file


class PdfFileError(Exception):
    """El PDF no se pudo escribir, con el motivo para el usuario."""


def write_pdf(raw: bytes, path: Path) -> None:
    """Reemplaza el que haya: el diálogo de guardar ya preguntó."""

    def check(written: bytes) -> None:
        if written != raw:
            raise PdfFileError(f"No se pudo guardar {path.name}: quedó mal escrito en el disco.")

    try:
        replace_file(path.resolve(), raw, check)
    except PermissionError as exc:
        raise PdfFileError(
            f"No se pudo guardar {path.name}: está abierto en otro programa "
            "o no tienes permiso para escribir en su carpeta."
        ) from exc
    except OSError as exc:
        raise PdfFileError(f"No se pudo guardar {path.name}: {exc.strerror}.") from exc
