"""Lo que la ventana hace con archivos: abrir, guardar como, recientes, copias y respaldos."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.desk import WorkbookDesk
from app.desk_views import BookView
from app.recovery import RecoveryKeeper
from app.workbooks import OpenWorkbook, WorkbookFileError
from services.files.recent_files import RecentFiles
from services.files.recovery_store import CopyDetails, RecoveryStore
from services.files.workbook_files import read_workbook
from services.ooxml.package import Package, PackageError


@dataclass(frozen=True, slots=True)
class FileView:
    """Un libro de la lista de recientes. when es hora local, en ISO 8601."""

    path: str
    name: str
    folder: str
    when: str


@dataclass(frozen=True, slots=True)
class LostView:
    """Un libro con cambios sin guardar de una sesión que se cerró de golpe."""

    key: str
    name: str
    folder: str
    when: str


@dataclass(frozen=True, slots=True)
class FilesView:
    recent: list[FileView]
    lost: list[LostView]


class FileDesk:
    """
    Pone alrededor del libro abierto lo que se recuerda entre una sesión y otra. Sin folder no
    se recuerda nada.
    """

    def __init__(self, desk: WorkbookDesk, folder: Path | None = None) -> None:
        self._desk = desk
        self._recent: RecentFiles | None = None
        self._store: RecoveryStore | None = None
        self._keeper: RecoveryKeeper | None = None
        if folder is not None:
            self._recent = RecentFiles(folder / "recientes.json")
            self._store = RecoveryStore(folder / "recuperacion")
            self._keeper = RecoveryKeeper(self._store, desk.draft)
            desk.watch(self._on_change)

    def files(self) -> FilesView:
        """Los recientes que siguen en su sitio y las copias que nadie ha recuperado."""
        recent = self._recent.read() if self._recent else []
        lost = self._store.lost() if self._store else []
        return FilesView(
            [
                FileView(item.path, *_place(item.path), item.opened_at)
                for item in recent
                if Path(item.path).is_file()
            ],
            [LostView(copy.key, *_place(copy.details.path), _iso(copy.saved_at)) for copy in lost],
        )

    def open(self, path: Path) -> BookView:
        view = self._desk.open(path)
        self._remember(view)
        return view

    def save_as(self, path: Path) -> BookView:
        """El diálogo de guardar ya preguntó si se pisa el archivo que haya en path."""
        view = self._desk.save_as(path)
        self._remember(view)
        return view

    def recover(self, key: str) -> BookView:
        """
        Abre una copia como cambios sin guardar de su libro. Solo se borra cuando esta sesión ya
        tiene la suya: si el disco no deja escribirla, se vuelve a ofrecer la próxima vez.
        """
        if self._store is None or self._keeper is None:
            raise WorkbookFileError("No hay copias de recuperación.")
        view = self._desk.show(_recovered(*self._store.read(key)))
        if self._keeper.try_flush():
            self._store.discard(key)
        self._remember(view)
        return view

    def discard_lost(self, key: str) -> None:
        if self._store is not None:
            self._store.discard(key)

    def discard_changes(self) -> None:
        """Se va a cerrar sin guardar, a sabiendas: no hay nada que recuperar después."""
        if self._keeper is not None:
            self._keeper.clear()

    def close(self) -> None:
        if self._keeper is not None:
            self._keeper.close()

    def _on_change(self, unsaved: bool) -> None:
        if self._keeper is None:
            return
        if unsaved:
            self._keeper.touch()
        else:
            self._keeper.clear()

    def _remember(self, view: BookView) -> None:
        if self._recent is not None:
            self._recent.add(Path(view.path).absolute(), datetime.now())


def _recovered(package: Package, details: CopyDetails) -> OpenWorkbook:
    """
    El libro de una copia. Si su archivo cambió o ya no está, guardar encima se rechaza con su
    mensaje y queda Guardar como.
    """
    path = Path(details.path)
    try:
        on_disk = read_workbook(path)
    except WorkbookFileError:
        on_disk = Package({})
    if on_disk.digest() != details.disk:
        on_disk = Package({})
    try:
        return OpenWorkbook(package, path, on_disk)
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo recuperar {path.name}: {exc}.") from exc


def _place(path: str) -> tuple[str, str]:
    """Nombre y carpeta."""
    return Path(path).name, str(Path(path).parent)


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")
