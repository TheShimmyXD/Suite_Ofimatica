"""Cambia las filas, las columnas y las hojas del libro abierto, y vuelve atrás."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.workbooks import OpenWorkbook, WorkbookFileError
from domain.sheets.editing import EditError
from domain.sheets.formatting import grown_over_merged
from domain.sheets.history import History
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.shifting import Shift
from domain.sheets.workbook import Visibility
from services.ooxml.package import Package, PackageError
from services.ooxml.structure import sheet_changes
from services.ooxml.structure.cut_cells import has_whole_columns, has_whole_rows
from services.ooxml.structure.cutting import cut_package
from services.ooxml.structure.lines import shift_package
from services.ooxml.structure.sheet_copy import duplicate
from services.ooxml.structure.sheets import delete_sheet, insert_sheet

# Cuántos libros anteriores se recuerdan: en el mayor de los medidos, cada uno ocupa hasta 10 MB.
MAX_BOOKS = 50


@dataclass(slots=True)
class StructureChange:
    """
    Un cambio del libro entero. before y after son los paquetes de los que se vuelve a leer;
    sheet y area, lo que se muestra al hacerlo, y sheet_before y area_before, al deshacerlo.
    """

    sheet: int
    sheet_before: int
    area: Area | None
    before: Package
    after: Package
    area_before: Area | None = None


def change_lines(
    book: OpenWorkbook, index: int, shift: Shift
) -> tuple[OpenWorkbook, StructureChange]:
    """El libro con filas o columnas de más o de menos. EditError si Excel no lo deja."""
    if not book.info.sheets[index].has_cells:
        raise EditError("Una hoja de gráfico no tiene celdas.")
    if shift.first < 1 or shift.count < 1 or shift.last > shift.size:
        raise EditError("Esas filas o columnas no caben en la hoja.")
    if shift.deletes and shift.count == shift.size:
        # Sin medir en Excel. Para vaciar la hoja ya está borrar el contenido.
        raise EditError("No se pueden borrar todas las filas o columnas de la hoja.")
    if shift.by_columns:
        area = Area(1, shift.first, MAX_ROW, shift.last)
    else:
        area = Area(shift.first, 1, shift.last, MAX_COLUMN)
    return _change(book, lambda package: shift_package(package, index, shift), index, index, area)


def cut_cells(
    book: OpenWorkbook, index: int, source: Area, to: int, target: Area
) -> tuple[OpenWorkbook, StructureChange | None]:
    """
    El libro con las celdas de source, de la hoja index, en la hoja to desde la primera celda de
    target. EditError si Excel no lo deja o la suite todavía no puede.
    """
    if not all(book.info.sheets[i].has_cells for i in (index, to)):
        raise EditError("Una hoja de gráfico no tiene celdas.")
    # Dentro de una combinada se pega desde su primera celda.
    corner = grown_over_merged(
        book.sheet(to), Area(target.top, target.left, target.top, target.left)
    )
    top = 1 if has_whole_columns(source) else corner.top
    left = 1 if has_whole_rows(source) else corner.left
    area = Area(top, left, top + source.bottom - source.top, left + source.right - source.left)
    if area.bottom > MAX_ROW or area.right > MAX_COLUMN:
        raise EditError("Lo cortado no cabe en la hoja desde esa celda.")
    if index == to and area == source:
        return book, None
    found, change = _change(
        book, lambda package: cut_package(package, index, source, to, (top, left)), to, index, area
    )
    change.area_before = source
    found.fit_moved(to, area)
    return found, change


def add_sheet(book: OpenWorkbook, index: int) -> tuple[OpenWorkbook, StructureChange]:
    """El libro con una hoja vacía antes de la que está en index; al final si no hay ninguna."""
    shown = _visible_near(book, index)
    return _change(book, lambda package: insert_sheet(package, index), index, shown, None)


def remove_sheet(book: OpenWorkbook, index: int) -> tuple[OpenWorkbook, StructureChange]:
    """El libro sin esa hoja. EditError si es la única visible."""
    near = _visible_near(book, index, skip=index)
    shown = near - (near > index)
    return _change(book, lambda package: delete_sheet(package, index), shown, index, None)


def rename_sheet(
    book: OpenWorkbook, index: int, name: str
) -> tuple[OpenWorkbook, StructureChange | None]:
    """El libro con otro nombre para esa hoja. EditError si Excel no lo acepta."""
    if name == book.info.sheets[index].name:
        return book, None
    return _change_sheet(
        book, lambda package: (sheet_changes.rename(package, index, name), index), index
    )


def move_sheet(
    book: OpenWorkbook, index: int, before: int
) -> tuple[OpenWorkbook, StructureChange | None]:
    """El libro con esa hoja antes de la que está en before; al final si no hay ninguna."""
    place = before - (before > index)
    if place == index:
        return book, None
    return _change_sheet(
        book, lambda package: (sheet_changes.move(package, index, place), place), index
    )


def copy_sheet(book: OpenWorkbook, index: int) -> tuple[OpenWorkbook, StructureChange]:
    """El libro con una copia de esa hoja, que queda a la vista."""
    return _change_sheet(book, lambda package: duplicate(package, index), index)


def show_sheet(
    book: OpenWorkbook, index: int, visible: bool
) -> tuple[OpenWorkbook, StructureChange | None]:
    """El libro con esa hoja a la vista u oculta. EditError si no quedaría ninguna."""
    if visible == (book.info.sheets[index].visibility is Visibility.VISIBLE):
        return book, None
    return _change_sheet(
        book, lambda package: (sheet_changes.show(package, index, visible), index), index
    )


def paint_tab(
    book: OpenWorkbook, index: int, color: str | None
) -> tuple[OpenWorkbook, StructureChange]:
    """El libro con esa pestaña de un color, RRGGBB, o sin él."""
    return _change_sheet(
        book, lambda package: (sheet_changes.paint_tab(package, index, color), index), index
    )


def restore(
    book: OpenWorkbook, package: Package, index: int
) -> tuple[OpenWorkbook, StructureChange]:
    """El libro con todo su contenido cambiado por el de package. index es la hoja a la vista."""
    before = book.current_package()
    found = book.with_package(package)
    # Al guardar, lo que se reemplaza pasa a ser el respaldo: restaurar también tiene vuelta.
    found.renew_backup()
    shown = _visible_near(found, index)
    return found, StructureChange(shown, index, None, before, package)


def step_back(book: OpenWorkbook, change: StructureChange) -> OpenWorkbook:
    """El libro de antes del cambio. Lo que hay ahora queda anotado para rehacerlo."""
    after = book.current_package()
    found = book.with_package(change.before)
    change.after = after
    return found


def step_forward(book: OpenWorkbook, change: StructureChange) -> OpenWorkbook:
    return book.with_package(change.after)


def forget_old_books(history: History) -> None:
    """Olvida lo más viejo cuando ya se recuerdan demasiados libros enteros."""
    places = [i for i, item in enumerate(history.done) if isinstance(item, StructureChange)]
    if len(places) > MAX_BOOKS:
        del history.done[: places[-MAX_BOOKS]]


def _visible_near(book: OpenWorkbook, index: int, skip: int | None = None) -> int:
    """La primera hoja con celdas a la vista desde index; si no hay, la última de las anteriores."""
    visible = [
        i
        for i, sheet in enumerate(book.info.sheets)
        if sheet.visibility is Visibility.VISIBLE and sheet.has_cells and i != skip
    ]
    return next((i for i in visible if i >= index), visible[-1] if visible else 0)


def _change(
    book: OpenWorkbook,
    make: Callable[[Package], Package],
    sheet: int,
    sheet_before: int,
    area: Area | None,
) -> tuple[OpenWorkbook, StructureChange]:
    before = book.current_package()
    after = _made(book, make, before)
    return book.with_package(after), StructureChange(sheet, sheet_before, area, before, after)


def _change_sheet(
    book: OpenWorkbook, make: Callable[[Package], tuple[Package, int]], index: int
) -> tuple[OpenWorkbook, StructureChange]:
    """make da el libro cambiado y dónde quedó la hoja: es la que se muestra, si se puede."""
    before = book.current_package()
    after, place = _made(book, make, before)
    found = book.with_package(after)
    shown, shown_before = _visible_near(found, place), _visible_near(book, index)
    return found, StructureChange(shown, shown_before, None, before, after)


def _made[T](book: OpenWorkbook, make: Callable[[Package], T], package: Package) -> T:
    try:
        return make(package)
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo cambiar {book.path.name}: {exc}.") from exc
