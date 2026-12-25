"""
Copias de recuperación: el libro con lo que aún no se ha guardado, fuera de su carpeta.

Cada proceso tiene una carpeta con candado. Una carpeta con copia y sin dueño vivo es de una
sesión que se cerró de golpe.
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from services.delimited.encoding import Encoding
from services.delimited.text_files import TextFormat
from services.files.folder_lock import FolderLock
from services.files.safe_write import replace_file
from services.files.workbook_files import WorkbookFileError, read_workbook
from services.ooxml.package import Package

logger = logging.getLogger(__name__)

# Termina en .xlsx aunque lleve macros: solo lo lee la suite, que mira el contenido.
_COPY_NAME = "copia.xlsx"
_DETAILS_NAME = "datos.json"
# Una carpeta vacía más nueva puede ser de otra ventana que apenas la está creando.
_EMPTY_SECONDS = 3600
_GONE = "Esa copia de recuperación ya no está."


@dataclass(frozen=True, slots=True)
class CopyDetails:
    """
    De qué libro es la copia: una ruta absoluta, o solo el nombre si aún no tenía archivo. disk
    es la huella del archivo sobre el que se editaba, y text, con qué está escrito si es un CSV.
    """

    path: str
    disk: str
    text: TextFormat | None = None

    def to_json(self) -> str:
        text = self.text and {**asdict(self.text), "encoding": self.text.encoding.value}
        return json.dumps({"path": self.path, "disk": self.disk, "text": text}, ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: str) -> CopyDetails:
        """ValueError, TypeError o KeyError si no lo escribió la suite."""
        data = json.loads(raw)
        text = data.get("text")
        if text is not None:
            encoding = Encoding(text["encoding"])
            text = TextFormat(str(text["delimiter"]), str(text["decimal"]), encoding)
        return cls(str(data["path"]), str(data["disk"]), text)


@dataclass(frozen=True, slots=True)
class LostCopy:
    """Una copia que dejó una sesión que ya no corre."""

    key: str
    details: CopyDetails
    saved_at: datetime


class RecoveryStore:
    def __init__(self, root: Path) -> None:
        self._root = root
        self._folder: Path | None = None
        self._lock: FolderLock | None = None

    def write(self, raw: bytes, details: CopyDetails) -> None:
        """Reemplaza la copia de este proceso. OSError si el disco no deja."""
        folder = self._own_folder()
        # Los datos van antes: una copia sin ellos no se podría ofrecer.
        replace_file(folder / _DETAILS_NAME, details.to_json().encode(), lambda _written: None)
        replace_file(folder / _COPY_NAME, raw, lambda _written: None)

    def clear(self) -> None:
        """Quita la copia de este proceso: lo editado ya está guardado o se descartó."""
        if self._folder is not None:
            (self._folder / _COPY_NAME).unlink(missing_ok=True)

    def close(self) -> None:
        """Suelta la carpeta. Si tiene copia, queda para la próxima vez que se abra la suite."""
        if self._folder is None or self._lock is None:
            return
        has_copy = (self._folder / _COPY_NAME).exists()
        self._lock.release()
        if not has_copy:
            shutil.rmtree(self._folder, ignore_errors=True)
        self._folder = self._lock = None

    def lost(self) -> list[LostCopy]:
        """Las copias sin dueño, de la más nueva a la más vieja. Quita las carpetas vacías."""
        found = []
        for folder in self._folders():
            with _owned(folder) as is_free:
                copy = _read_copy(folder) if is_free else None
            if copy is not None:
                found.append(copy)
            elif is_free and _is_leftover(folder):
                shutil.rmtree(folder, ignore_errors=True)
        return sorted(found, key=lambda copy: copy.saved_at, reverse=True)

    def read(self, key: str) -> tuple[Package, CopyDetails]:
        """El libro de una copia sin dueño, que sigue ahí. WorkbookFileError si no se puede."""
        folder = self._find(key)
        with _owned(folder) as is_free:
            copy = _read_copy(folder) if is_free else None
            if copy is None:
                raise WorkbookFileError(_GONE)
            return read_workbook(folder / _COPY_NAME), copy.details

    def discard(self, key: str) -> None:
        """Borra una copia sin dueño. WorkbookFileError si ya no está o es de otra ventana."""
        folder = self._find(key)
        with _owned(folder) as is_free:
            if not is_free:
                raise WorkbookFileError(_GONE)
            (folder / _COPY_NAME).unlink(missing_ok=True)
        shutil.rmtree(folder, ignore_errors=True)

    def _own_folder(self) -> Path:
        if self._folder is not None and self._folder.is_dir():
            return self._folder
        self.close()
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = None
        while lock is None:
            # None es que otra ventana la está mirando justo ahora: se deja y se hace otra.
            folder = Path(tempfile.mkdtemp(prefix="sesion-", dir=self._root))
            lock = FolderLock.take(folder)
        self._folder, self._lock = folder, lock
        return folder

    def _folders(self) -> list[Path]:
        try:
            return [folder for folder in self._root.iterdir() if folder.is_dir()]
        except FileNotFoundError:
            return []

    def _find(self, key: str) -> Path:
        # Se busca entre las que hay: la clave llega de afuera y no puede armar una ruta.
        folder = next((folder for folder in self._folders() if folder.name == key), None)
        if folder is None:
            raise WorkbookFileError(_GONE)
        return folder


@contextmanager
def _owned(folder: Path) -> Iterator[bool]:
    """Si la carpeta no tenía dueño vivo; mientras dure, lo es este proceso."""
    try:
        lock = FolderLock.take(folder)
    except OSError:
        lock = None
    try:
        yield lock is not None
    finally:
        if lock is not None:
            lock.release()


def _is_leftover(folder: Path) -> bool:
    """Sin copia y ya vieja. Una copia que no se puede leer no se borra: es trabajo de alguien."""
    if (folder / _COPY_NAME).exists():
        return False
    return time.time() - folder.stat().st_mtime > _EMPTY_SECONDS


def _read_copy(folder: Path) -> LostCopy | None:
    """None si no hay copia o no se sabe de qué libro es."""
    copy = folder / _COPY_NAME
    try:
        saved_at = datetime.fromtimestamp(copy.stat().st_mtime)
        details = CopyDetails.from_json((folder / _DETAILS_NAME).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError) as exc:
        logger.warning("Copia de recuperación sin datos legibles: %s", type(exc).__name__)
        return None
    return LostCopy(folder.name, details, saved_at)
