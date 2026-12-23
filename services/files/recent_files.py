"""La lista de libros abiertos hace poco, en un archivo de la carpeta de datos del usuario."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from services.files.safe_write import replace_file

logger = logging.getLogger(__name__)

MAX_RECENT = 12


@dataclass(frozen=True, slots=True)
class RecentFile:
    path: str
    # Hora local, en ISO 8601.
    opened_at: str


class RecentFiles:
    """Del más reciente al más antiguo. Si la lista falla, se trabaja sin ella."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> list[RecentFile]:
        """Vacía si no existe o está dañada: perderla no impide abrir libros."""
        try:
            items = json.loads(self._path.read_text(encoding="utf-8"))
            return [RecentFile(str(item["path"]), str(item["opened_at"])) for item in items]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, TypeError, KeyError) as exc:
            logger.warning("No se pudo leer la lista de recientes: %s", type(exc).__name__)
            return []

    def add(self, path: Path, now: datetime) -> None:
        """Pone el libro de primero, una sola vez."""
        new = RecentFile(str(path), now.isoformat(timespec="seconds"))
        self._write([new, *(item for item in self.read() if item.path != new.path)])

    def remove(self, path: str) -> None:
        self._write([item for item in self.read() if item.path != path])

    def _write(self, items: list[RecentFile]) -> None:
        raw = json.dumps([asdict(item) for item in items[:MAX_RECENT]], ensure_ascii=False)
        try:
            self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            replace_file(self._path, raw.encode(), lambda _written: None)
        except OSError as exc:
            logger.warning("No se pudo guardar la lista de recientes: %s", type(exc).__name__)
