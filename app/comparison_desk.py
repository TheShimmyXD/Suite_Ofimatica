"""Compara el libro abierto con su respaldo o con otro archivo."""

from __future__ import annotations

from pathlib import Path

from app.comparison_views import ComparisonView, SideTexts, comparison_view
from app.desk import WorkbookDesk
from app.desk_views import DeskError
from app.workbooks import OpenWorkbook, open_workbook
from domain.comparing.comparing import compare_versions
from domain.comparing.differences import Comparison
from domain.comparing.version import Version

_NO_BACKUP = "El libro aún no tiene respaldo: se crea al guardar cambios."


class ComparisonDesk:
    """
    La otra versión va en su propio escritorio, así que la ventana la pinta igual que el libro.
    Nada la edita ni la guarda. Se comparan los cambios sin guardar del libro abierto, y los
    resultados de la otra versión son los que trae su archivo: recalcularla puede tardar mucho.
    """

    def __init__(self, desk: WorkbookDesk) -> None:
        self._desk = desk
        self._other: WorkbookDesk | None = None

    @property
    def other(self) -> WorkbookDesk:
        """La versión con que se compara. DeskError si no se está comparando."""
        if self._other is None:
            raise DeskError("No se está comparando el libro con otra versión.")
        return self._other

    def with_backup(self) -> ComparisonView:
        backup, current = self._desk.backup(), self._desk.current()
        if backup is None or current is None:
            raise DeskError(_NO_BACKUP)
        return self.with_file(Path(current.path).resolve().with_name(backup.name))

    def with_file(self, path: Path) -> ComparisonView:
        """El archivo es la versión de antes y el libro abierto, la de ahora."""
        other = open_workbook(path)
        desk = WorkbookDesk()
        shown = desk.show(other)

        def compare(book: OpenWorkbook) -> ComparisonView:
            return comparison_view(
                compare_books(other, book),
                shown,
                SideTexts(other, desk.protection),
                SideTexts(book, self._desk.protection),
                other.info.sheets,
                book.info.sheets,
            )

        found = self._desk.read(0, compare)
        self._other = desk
        return found

    def close(self) -> None:
        self._other = None


def compare_books(old: OpenWorkbook, new: OpenWorkbook) -> Comparison:
    return compare_versions(_version(old), _version(new))


def _version(book: OpenWorkbook) -> Version:
    sheets = [book.sheet(index) for index in range(len(book.info.sheets))]
    return Version(book.info.sheets, sheets, book.info.styles)
