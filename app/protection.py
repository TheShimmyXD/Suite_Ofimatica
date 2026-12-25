"""Las hojas protegidas del libro abierto: qué no se deja hacer en ellas, y quitar la protección."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from app.sheet_layout import ProtectionView
from app.structure import StructureChange
from app.workbooks import OpenWorkbook
from domain.sheets.cells import Cell
from domain.sheets.editing import EditError
from domain.sheets.free_areas import free_areas
from domain.sheets.history import Change, Snapshot
from domain.sheets.protection import Permission, SheetProtection, locked_cell
from domain.sheets.protection_key import UnknownKeyError
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.shifting import Shift
from services.ooxml.protection_reader import read_protection
from services.ooxml.protection_writer import without_protection
from services.ooxml.validation_keeper import with_old_validations

Spot = tuple[int, int]

_HOW = "Para hacerlo, quita la protección con clic derecho en su pestaña."
LOCKED = f"La hoja está protegida y ahí hay celdas bloqueadas. {_HOW}"
_NOT_ALLOWED = {
    Permission.FORMAT_CELLS: "cambiar el formato de las celdas",
    Permission.FORMAT_COLUMNS: "cambiar el ancho de las columnas, ocultarlas ni mostrarlas",
    Permission.FORMAT_ROWS: "cambiar el alto de las filas, ocultarlas ni mostrarlas",
    Permission.INSERT_COLUMNS: "insertar columnas",
    Permission.INSERT_ROWS: "insertar filas",
    Permission.DELETE_COLUMNS: "eliminar columnas",
    Permission.DELETE_ROWS: "eliminar filas",
    Permission.SORT: "ordenar",
    Permission.FILTER: "filtrar",
    Permission.OBJECTS: "cambiar las notas",
}


class ProtectedSheetError(EditError):
    """Lo pedido no se puede hacer mientras la hoja siga protegida."""


class ProtectionBook:
    """La protección de cada hoja. Se lee una vez, mientras su parte no cambie."""

    def __init__(self) -> None:
        self._read: dict[str, tuple[bytes, SheetProtection | None]] = {}

    def of_sheet(self, book: OpenWorkbook, index: int) -> SheetProtection | None:
        """None si la hoja no está protegida."""
        part = book.info.sheets[index].part
        data = book.part(part) or b""
        known = self._read.get(part)
        if known is None or known[0] is not data:
            known = self._read[part] = data, read_protection(data, part)
        return known[1]

    def view(self, book: OpenWorkbook, index: int) -> ProtectionView | None:
        found = self.of_sheet(book, index)
        if found is None:
            return None
        styles = book.info.styles
        return ProtectionView(
            found.allows(Permission.SELECT_LOCKED),
            found.allows(Permission.SELECT_UNLOCKED),
            free_areas(book.sheet(index), found, lambda style: styles[style].is_locked),
            LOCKED,
        )

    def is_locked(self, book: OpenWorkbook, index: int, area: Area) -> bool:
        """Si en el área hay alguna celda que no se puede editar."""
        found = self.of_sheet(book, index)
        if found is None:
            return False
        styles = book.info.styles
        spot = locked_cell(book.sheet(index), area, found, lambda style: styles[style].is_locked)
        return spot is not None

    def hides_formula(self, book: OpenWorkbook, index: int, spot: Spot) -> bool:
        """Si la barra no muestra lo que hay en la celda."""
        style = book.info.styles[book.sheet(index).style_at(*spot)]
        return style.is_hidden and self.of_sheet(book, index) is not None

    def check_cells(self, book: OpenWorkbook, index: int, area: Area) -> None:
        """ProtectedSheetError si en el área hay celdas bloqueadas, aunque estén vacías."""
        if self.is_locked(book, index, area):
            raise ProtectedSheetError(LOCKED)

    def why_not(self, book: OpenWorkbook, index: int, permission: Permission) -> str | None:
        """Por qué no se puede hacer eso en la hoja; None si se puede."""
        found = self.of_sheet(book, index)
        if found is None or found.allows(permission):
            return None
        return f"La hoja está protegida y no deja {_NOT_ALLOWED[permission]}. {_HOW}"

    def check_allowed(self, book: OpenWorkbook, index: int, permission: Permission) -> None:
        """ProtectedSheetError si la hoja está protegida y no permite eso."""
        if why := self.why_not(book, index, permission):
            raise ProtectedSheetError(why)

    def check_open(self, book: OpenWorkbook, index: int, what: str) -> None:
        """ProtectedSheetError si la hoja está protegida: hay cosas que ningún permiso deja."""
        if self.of_sheet(book, index) is not None:
            raise ProtectedSheetError(f"La hoja está protegida y no deja {what}. {_HOW}")

    def check_shift(self, book: OpenWorkbook, index: int, shift: Shift) -> None:
        """Insertar solo pide el permiso; borrar, además, que todas esas celdas sean libres."""
        rows, columns = (
            (Permission.DELETE_ROWS, Permission.DELETE_COLUMNS)
            if shift.deletes
            else (Permission.INSERT_ROWS, Permission.INSERT_COLUMNS)
        )
        self.check_allowed(book, index, columns if shift.by_columns else rows)
        if shift.deletes:
            area = (
                Area(1, shift.first, MAX_ROW, shift.last)
                if shift.by_columns
                else Area(shift.first, 1, shift.last, MAX_COLUMN)
            )
            self.check_cells(book, index, area)

    def check_change(self, book: OpenWorkbook, change: Change) -> None:
        """
        ProtectedSheetError si un cambio ya hecho toca lo que la hoja protege: entonces lo
        deshace. Mira las celdas que cambiaron, así que vale para cualquier forma de cambiarlas.
        """
        found = self.of_sheet(book, change.sheet)
        if found is None:
            return
        try:
            self._check_change(book, change, found)
        except ProtectedSheetError:
            book.put_back(change.sheet, change.before)
            # Con algo sin calcular, el formato condicional no se vería hasta la próxima edición.
            book.recalculate()
            raise

    def _check_change(self, book: OpenWorkbook, change: Change, found: SheetProtection) -> None:
        before, after = change.before, change.after
        if before.merged != after.merged:
            raise ProtectedSheetError(f"La hoja está protegida y no deja combinar celdas. {_HOW}")
        # Filtrar tiene su propio permiso, que se mira antes de hacerlo.
        if before.lines != after.lines and not change.by_filter:
            is_wide = before.lines.columns != after.lines.columns
            permission = Permission.FORMAT_COLUMNS if is_wide else Permission.FORMAT_ROWS
            self.check_allowed(book, change.sheet, permission)
        styles, sheet = book.info.styles, book.sheet(change.sheet)
        for spot, old in before.cells.items():
            style = sheet.band_style(*spot) if old is None else old.style
            if not styles[style].is_locked or found.opens(Area(*spot, *spot)):
                continue
            is_format = _content(old) == _content(after.cells[spot])
            if not (is_format and found.allows(Permission.FORMAT_CELLS)):
                raise ProtectedSheetError(LOCKED)

    def keep_formats(self, book: OpenWorkbook, change: Change) -> Change:
        """
        Lo pegado o rellenado, como lo deja Excel en una hoja protegida: cada celda sigue libre
        o bloqueada como estaba, con su validación y, si la hoja no deja cambiar formatos, con el
        suyo y sin las reglas de lo copiado.
        """
        found = self.of_sheet(book, change.sheet)
        if found is None:
            return change
        self.check_change(book, change)
        sheet, before, after = book.sheet(change.sheet), change.before, change.after
        olds = {
            spot: sheet.band_style(*spot) if old is None else old.style
            for spot, old in before.cells.items()
        }
        cells = self._restyled(book, found, olds, after.cells)
        if not found.allows(Permission.FORMAT_CELLS):
            after = replace(after, extras=before.extras)
        elif after.extras is not None:
            data = book.part(book.info.sheets[change.sheet].part)
            kept_rules = with_old_validations(data, after.extras, before.extras)
            after = replace(after, extras=kept_rules)
        kept = replace(change, after=replace(after, cells=cells))
        book.put_back(change.sheet, kept.after)
        if after.extras == before.extras and all(
            _same(before.cells[spot], cell, olds[spot]) for spot, cell in cells.items()
        ):
            book.put_back(change.sheet, before)
            return Change(change.sheet, Snapshot({}), Snapshot({}))
        return kept

    def keep_free(self, old: OpenWorkbook, new: OpenWorkbook, index: int, source: Area) -> None:
        """
        Al cortar, la celda de donde sale todo queda como una nueva, que nace bloqueada; en una
        hoja protegida Excel la deja libre. old es el libro de antes, y new, el de después.
        """
        if self.of_sheet(old, index) is None:
            return
        sheet, cells = new.sheet(index), {}
        for row, column, _ in old.sheet(index).cells_in(source):
            style = new.style_with_lock(sheet.style_at(row, column), is_locked=False)
            cells[row, column] = replace(sheet.cell(row, column) or Cell(), style=style)
        new.put_back(index, Snapshot(cells))

    def _restyled(
        self,
        book: OpenWorkbook,
        found: SheetProtection,
        olds: Mapping[Spot, int],
        cells: Mapping[Spot, Cell | None],
    ) -> dict[Spot, Cell | None]:
        """Esas celdas con su formato de antes o, si se puede cambiar, solo con su bloqueo."""
        takes_format = found.allows(Permission.FORMAT_CELLS)
        made: dict[Spot, Cell | None] = {}
        for spot, cell in cells.items():
            style = olds[spot]
            if takes_format and cell is not None:
                style = book.style_with_lock(cell.style, book.info.styles[style].is_locked)
            made[spot] = replace(cell or Cell(), style=style)
        return made


def unprotect(
    book: OpenWorkbook, index: int, password: str
) -> tuple[OpenWorkbook, StructureChange | None]:
    """El libro sin la protección de esa hoja. EditError si la clave no es esa."""
    found = ProtectionBook().of_sheet(book, index)
    if found is None:
        return book, None
    if found.key is not None:
        try:
            opens = found.key.opens_with(password)
        except UnknownKeyError as exc:
            raise EditError(
                "La clave de esta hoja está guardada de una forma que la suite no sabe comprobar."
            ) from exc
        if not opens:
            raise EditError(
                "Esa no es la clave de la hoja. Revisa las mayúsculas, las minúsculas y Bloq Mayús."
            )
    before = book.current_package()
    after = without_protection(before, book.info.sheets[index].part)
    return book.with_package(after), StructureChange(index, index, None, before, after)


def _content(cell: Cell | None) -> object:
    return None if cell is None else (cell.value, cell.formula)


def _same(old: Cell | None, new: Cell | None, style: int) -> bool:
    """Si la celda quedó como estaba."""
    return (
        _content(old or Cell()) == _content(new or Cell())
        and new is not None
        and new.style == style
    )
