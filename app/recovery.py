"""Mantiene al día la copia de recuperación del libro abierto, sin frenar a quien edita."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.workbooks import WorkbookFileError
from services.delimited.text_files import TextFile
from services.files.recovery_store import CopyDetails, RecoveryStore
from services.ooxml.package import Package

logger = logging.getLogger(__name__)

# Segundos sin cambios antes de copiar.
MIN_PAUSE = 0.3
# En un libro grande la pausa crece: la copia ocupa como mucho un quinto del tiempo.
PAUSE_PER_COST = 4
# Aunque no se deje de editar, no pasa más de esto sin una copia.
MAX_WAIT = 10.0


@dataclass(frozen=True, slots=True)
class Draft:
    """
    El libro con lo que aún no se ha guardado, y lo que hay en su archivo. La ruta es absoluta
    si lo tiene; la de un libro nuevo es solo su nombre.
    """

    package: Package
    path: Path
    on_disk: Package | TextFile


class RecoveryKeeper:
    """
    touch() avisa de un cambio y vuelve enseguida; un hilo aparte escribe la copia. read_draft
    pide el libro de ese momento, o None si no tiene nada sin guardar.
    """

    def __init__(self, store: RecoveryStore, read_draft: Callable[[], Draft | None]) -> None:
        self._store = store
        self._read_draft = read_draft
        self._changed = threading.Condition()
        self._disk = threading.Lock()
        self._thread: threading.Thread | None = None
        self._is_closed = False
        # Si hay cambios que la copia no tiene, y cuándo llegaron el primero y el último.
        self._pending = False
        self._first = self._last = 0.0
        # Sube cada vez que lo copiado deja de servir: una copia a medio hacer no se escribe.
        self._generation = 0
        self._pause = MIN_PAUSE
        self._known: tuple[Package | TextFile, str] | None = None

    def touch(self) -> None:
        now = time.monotonic()
        with self._changed:
            if self._is_closed:
                return
            if not self._pending:
                self._first = now
            self._pending, self._last = True, now
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="recovery", daemon=True)
                self._thread.start()
            self._changed.notify_all()

    def clear(self) -> None:
        """Lo editado ya está guardado, se deshizo o se descartó: la copia sobra."""
        with self._changed:
            self._pending = False
            self._generation += 1
        with self._disk:
            try:
                self._store.clear()
            except OSError as exc:
                logger.warning("No se pudo quitar la copia: %s", type(exc).__name__)

    def try_flush(self) -> bool:
        """Escribe la copia ahora. Sin ella se puede seguir trabajando: el fallo solo se anota."""
        try:
            self._flush()
        except (OSError, WorkbookFileError) as exc:
            logger.warning("No se pudo escribir la copia: %s", type(exc).__name__)
            return False
        return True

    def _flush(self) -> None:
        with self._changed:
            self._pending = False
            generation = self._generation
        started = time.perf_counter()
        draft = self._read_draft()
        if draft is None:
            return
        raw = draft.package.to_bytes()
        text = draft.on_disk.format if isinstance(draft.on_disk, TextFile) else None
        details = CopyDetails(str(draft.path), self._digest(draft.on_disk), text)
        with self._disk:
            if generation == self._generation:
                self._store.write(raw, details)
        self._pause = max(MIN_PAUSE, PAUSE_PER_COST * (time.perf_counter() - started))

    def close(self) -> None:
        """Copia lo que falte y suelta la carpeta. La copia queda si nadie la descartó."""
        with self._changed:
            self._is_closed = True
            self._changed.notify_all()
        if self._thread is not None:
            self._thread.join()
        if self._pending:
            self.try_flush()
        self._store.close()

    def _run(self) -> None:
        while self._wait_for_pause():
            self.try_flush()

    def _wait_for_pause(self) -> bool:
        """Espera a que haya cambios y a que se deje de editar. False al cerrar."""
        with self._changed:
            while not self._is_closed:
                if not self._pending:
                    self._changed.wait()
                    continue
                due = min(self._last + self._pause, self._first + MAX_WAIT)
                left = due - time.monotonic()
                if left <= 0:
                    return True
                self._changed.wait(left)
            return False

    def _digest(self, on_disk: Package | TextFile) -> str:
        """La huella del archivo, que solo cambia al guardar o al abrir otro."""
        if self._known is None or self._known[0] is not on_disk:
            self._known = on_disk, on_disk.digest()
        return self._known[1]
