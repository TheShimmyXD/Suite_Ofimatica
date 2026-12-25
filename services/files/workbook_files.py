"""Abre y guarda libros de Excel. Todo fallo sale como WorkbookFileError, con texto para mostrar."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from pathlib import Path

from services.files.safe_write import replace_file
from services.ooxml.package import Package, PackageError, read_package

logger = logging.getLogger(__name__)

_PLAIN_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
_MACRO_TYPE = "application/vnd.ms-excel.sheet.macroEnabled.main+xml"
WORKBOOK_TYPES = frozenset({_PLAIN_TYPE, _MACRO_TYPE})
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
    raw = read_file(path)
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


def read_file(path: Path) -> bytes:
    """El archivo entero, sea lo que sea. WorkbookFileError si no se puede."""
    try:
        return path.read_bytes()
    except FileNotFoundError as exc:
        raise WorkbookFileError(f"No existe el archivo {path.name}.") from exc
    except OSError as exc:
        raise WorkbookFileError(f"No se pudo leer {path.name}: {exc.strerror}.") from exc


def write_new_workbook(package: Package, path: Path) -> None:
    """Escribe el libro en un archivo nuevo. Nunca pisa uno que ya existe."""
    write_new_file(package.to_bytes(), path)


def write_new_file(raw: bytes, path: Path) -> None:
    """Lo mismo, con los bytes que sean."""
    try:
        with path.open("xb") as target:
            try:
                target.write(raw)
                target.flush()
            except OSError:
                # Lo escrito a medias es de este guardado: se quita para poder repetirlo.
                target.close()
                path.unlink()
                raise
    except FileExistsError as exc:
        raise WorkbookFileError(f"Ya existe {path.name}; elige otro nombre.") from exc
    except OSError as exc:
        raise WorkbookFileError(f"No se pudo guardar {path.name}: {exc.strerror}.") from exc
    logger.info("Libro guardado: %d bytes", len(raw))


def named_for(package: Package, path: Path) -> Path:
    """
    La ruta con la extensión que le toca al libro, puesta si falta. WorkbookFileError si trae la
    del otro tipo: cambiar de tipo no es cambiar de nombre.
    """
    has_macros = _MACRO_TYPE in package.content_types()
    right, other = (".xlsm", ".xlsx") if has_macros else (".xlsx", ".xlsm")
    if path.suffix.lower() == right:
        return path
    if path.suffix.lower() == other:
        kind = "tiene macros" if has_macros else "no tiene macros"
        raise WorkbookFileError(f"El libro {kind}: su nombre debe terminar en {right}.")
    return path.with_name(path.name + right)


def overwrite_workbook(package: Package, path: Path) -> None:
    """Escribe el libro sobre otro que ya existe, del que deja un respaldo."""
    overwrite_file(package.to_bytes(), path)


def overwrite_file(raw: bytes, path: Path) -> None:
    """Lo mismo, con los bytes que sean."""
    path = path.resolve()
    try:
        if not os.access(path, os.W_OK):
            raise WorkbookFileError(f"{path.name} es de solo lectura. Elige otro nombre.")
        current = path.read_bytes()
        replace_file(backup_path(path), current, _must_be(current))
        replace_file(path, raw, _must_be(raw))
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo guardar {path.name}: {exc}.") from exc
    except OSError as exc:
        raise WorkbookFileError(f"No se pudo guardar {path.name}: {exc.strerror}.") from exc
    logger.info("Libro escrito sobre otro: %d bytes", len(raw))


def _must_be(expected: bytes) -> Callable[[bytes], None]:
    def check(written: bytes) -> None:
        if written != expected:
            raise PackageError("lo escrito en el disco no coincide con el libro")

    return check


def backup_path(path: Path) -> Path:
    """Libro.xlsx se respalda en Libro.respaldo.xlsx, que Excel abre con doble clic."""
    return path.with_name(f"{path.stem}.respaldo{path.suffix}")


def replace_workbook(path: Path, before: Package, after: Package, *, backup: bool) -> None:
    """
    Guarda sobre el libro abierto, que en el disco debe seguir siendo before.

    Con backup deja antes una copia exacta del archivo que va a reemplazar. Ante cualquier
    fallo el libro del disco queda como estaba.
    """

    def is_before(current: bytes) -> bool:
        try:
            return read_package(current) == before
        except PackageError:
            return False

    def check(written: bytes) -> None:
        if read_package(written) != after:
            raise PackageError("lo escrito en el disco no coincide con el libro")

    _replace(path, after.to_bytes(), is_before, check, backup=backup)


def replace_known_file(path: Path, before: bytes | None, raw: bytes, *, backup: bool) -> None:
    """Igual, con un archivo que no es un libro: before son sus bytes, o None si cambió."""
    _replace(path, raw, lambda current: current == before, _must_be(raw), backup=backup)


def _replace(
    path: Path,
    raw: bytes,
    is_before: Callable[[bytes], bool],
    check: Callable[[bytes], None],
    *,
    backup: bool,
) -> None:
    # Con un enlace se reemplaza el libro al que apunta, no el enlace.
    path = path.resolve()
    try:
        current = path.read_bytes()
        _check_replaceable(path, is_same=is_before(current))
        if backup:
            replace_file(backup_path(path), current, _must_be(current))
        replace_file(path, raw, check)
    except FileNotFoundError as exc:
        raise WorkbookFileError(
            f"{path.name} ya no está en su carpeta. Guárdalo con otro nombre."
        ) from exc
    except PermissionError as exc:
        raise WorkbookFileError(
            f"No se pudo guardar {path.name}: está abierto en otro programa "
            "o no tienes permiso para escribir en su carpeta."
        ) from exc
    except OSError as exc:
        raise WorkbookFileError(f"No se pudo guardar {path.name}: {exc.strerror}.") from exc
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo guardar {path.name}: {exc}.") from exc
    logger.info("Libro reemplazado: %d bytes", len(raw))


def _check_replaceable(path: Path, *, is_same: bool) -> None:
    """Reemplazar no respeta el permiso de solo lectura del archivo; por eso se mira aquí."""
    if not os.access(path, os.W_OK):
        raise WorkbookFileError(f"{path.name} es de solo lectura. Guárdalo con otro nombre.")
    if not is_same:
        raise WorkbookFileError(
            f"{path.name} cambió en el disco desde que lo abriste. "
            "Guárdalo con otro nombre para no perder ninguna de las dos versiones."
        )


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
