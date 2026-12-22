"""Abre y guarda libros de Excel. Todo fallo sale como WorkbookFileError, con texto para mostrar."""

from __future__ import annotations

import logging
from pathlib import Path

from services.ooxml.package import Package, PackageError, read_package

logger = logging.getLogger(__name__)

WORKBOOK_TYPES = frozenset(
    {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
        "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
    }
)
_ZIP_SIGNATURE = b"PK"
_OLE_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")
# Office mete el libro con contraseña dentro de un archivo OLE, en una entrada con este nombre.
_ENCRYPTED_ENTRY = "EncryptedPackage".encode("utf-16-le")
_UTF8_BOM = b"\xef\xbb\xbf"
_HTML_STARTS = (b"<html", b"<!doctype html")


class WorkbookFileError(Exception):
    """No se pudo abrir o guardar el libro. El mensaje se muestra tal cual."""


def read_workbook(path: Path) -> Package:
    """Lee el libro entero en memoria; el archivo queda libre al terminar."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError as exc:
        raise WorkbookFileError(f"No existe el archivo {path.name}.") from exc
    except OSError as exc:
        raise WorkbookFileError(f"No se pudo leer {path.name}: {exc.strerror}.") from exc
    reason = _why_not_zip(raw)
    if reason:
        raise WorkbookFileError(f"{path.name} {reason}")
    try:
        package = read_package(raw)
        types = package.content_types()
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo abrir {path.name}: {exc}.") from exc
    if not types & WORKBOOK_TYPES:
        raise WorkbookFileError(f"{path.name} no es un libro de Excel (.xlsx o .xlsm).")
    logger.info("Libro abierto: %d partes, %d bytes", len(package.parts), len(raw))
    return package


def write_new_workbook(package: Package, path: Path) -> None:
    """Escribe el libro en un archivo nuevo. Nunca pisa uno que ya existe."""
    raw = package.to_bytes()
    try:
        with path.open("xb") as target:
            target.write(raw)
    except FileExistsError as exc:
        raise WorkbookFileError(f"Ya existe {path.name}; elige otro nombre.") from exc
    except OSError as exc:
        raise WorkbookFileError(f"No se pudo guardar {path.name}: {exc.strerror}.") from exc
    logger.info("Libro guardado: %d partes, %d bytes", len(package.parts), len(raw))


def _why_not_zip(raw: bytes) -> str | None:
    """
    Por qué el archivo no es un libro moderno, o None si parece un zip.

    Se mira el comienzo y no zipfile.is_zipfile, que da por buenos algunos .xls antiguos.
    """
    if raw.startswith(_ZIP_SIGNATURE):
        return None
    if not raw:
        return "está vacío."
    if raw.startswith(_OLE_SIGNATURE):
        if _ENCRYPTED_ENTRY in raw:
            return "está protegido con contraseña. Quítala en Excel y vuelve a abrirlo."
        return (
            "es un libro antiguo de Excel (.xls). Guárdalo en Excel como .xlsx y ábrelo de nuevo."
        )
    if raw.removeprefix(_UTF8_BOM).lstrip()[:20].lower().startswith(_HTML_STARTS):
        return "es una página web con extensión de Excel, no un libro. Descárgalo de nuevo."
    return "no es un libro de Excel (.xlsx o .xlsm)."
