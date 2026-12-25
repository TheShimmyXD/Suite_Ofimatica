"""El libro que está abierto en la ventana y lo que ella puede pedir de él."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

from app.annotation_views import AnnotationsView, address_to_open, annotations_view
from app.annotations import Annotations, NoteChange
from app.book_view import book_view
from app.cell_look import StyleView, style_views
from app.cell_views import cell_views, typed_text
from app.desk_views import (
    AutoSummed,
    BackupView,
    BookView,
    CellEntry,
    CellView,
    DeskError,
    Edited,
    EditState,
    FormatChoices,
    Place,
    Spot,
    SummaryView,
)
from app.formula_helps import HelpsView, auto_sum_of, helps_of, sum_draft
from app.protection import ProtectionBook
from app.recovery import Draft
from app.sheet_layout import SheetLayout, rules_note, sheet_layout
from app.structure import (
    StructureChange,
    add_sheet,
    change_lines,
    copy_sheet,
    forget_old_books,
    move_sheet,
    paint_tab,
    remove_sheet,
    rename_sheet,
    restore,
    show_sheet,
    step_back,
    step_forward,
)
from app.workbooks import OpenWorkbook, TextFormat, WorkbookFileError, open_workbook
from domain.formats.decimals import with_decimals
from domain.formats.gallery import NUMBER_CHOICES
from domain.formulas.auto_sum import adds_the_same
from domain.sheets.cell_text import format_code
from domain.sheets.cells import Formula, Sheet
from domain.sheets.destination import DestinationError, find_destination
from domain.sheets.editing import EditError, own_formula
from domain.sheets.entry import read_entry
from domain.sheets.fonts import measure
from domain.sheets.formatting import FormatChange
from domain.sheets.history import Change, History, Snapshot
from domain.sheets.lines import has_whole_columns, has_whole_rows
from domain.sheets.merging import Merge
from domain.sheets.navigation import edge_of_data
from domain.sheets.protection import Permission
from domain.sheets.references import Area
from domain.sheets.shifting import Shift
from domain.sheets.summary import summarize, summary_text
from domain.sheets.workbook import Visibility
from services.desktop.system import open_address, user_name
from services.files.workbook_files import backup_path
from services.ooxml.images import image_type

logger = logging.getLogger(__name__)

# Mira el libro ya calculado; EditError si lo escrito no puede quedar.
Check = Callable[[OpenWorkbook], None]

# Más de lo que cabe en una pantalla grande: la ventana pide lo que se ve, no la hoja entera.
MAX_AREA_CELLS = 20_000
# Con más, cada celda guardaría su formato y el libro crecería sin necesidad.
MAX_FORMAT_CELLS = 100_000


class WorkbookDesk:
    """
    Un libro abierto a la vez. La API atiende cada pedido en un hilo distinto y el libro no
    está hecho para eso: el candado los pone en fila.
    """

    def __init__(self, requested: Path | None = None, author: str | None = None) -> None:
        # El libro con que se lanzó la ventana. Lo abre ella, y así un error se ve en la pantalla.
        self.requested = requested
        # Quién firma las notas nuevas: si no se dice, el usuario del equipo.
        self._author = user_name() if author is None else author
        self._book: OpenWorkbook | None = None
        # Un libro nuevo no tiene archivo hasta Guardar como: su ruta es el nombre que se propone.
        self._is_new = False
        self._history: History[Change | StructureChange | NoteChange] = History()
        self._lock = threading.Lock()
        self._on_change: Callable[[bool], None] = lambda _unsaved: None
        self.protection = ProtectionBook()

    def watch(self, on_change: Callable[[bool], None]) -> None:
        """
        Tras cada orden que pudo cambiar el libro, on_change recibe si tiene algo sin guardar.
        Se llama con el libro ocupado: no debe tardar ni pedirle nada al escritorio.
        """
        self._on_change = on_change

    def open(self, path: Path, text: TextFormat | None = None) -> BookView:
        """WorkbookFileError si no se puede; el libro que estaba abierto sigue abierto."""
        return self.show(open_workbook(path, text))

    def show(self, book: OpenWorkbook, *, is_new: bool = False) -> BookView:
        """Pone ese libro en lugar del que estaba abierto. is_new: todavía no tiene archivo."""
        with self._lock:
            self._book, self._is_new = book, is_new
            self._history = History()
            self.requested = None
            # Lo que quedara del anterior ya no se quiere, aunque este también traiga cambios.
            self._on_change(False)
            self._on_change(book.has_changes)
            return self._view(book)

    def current(self) -> BookView | None:
        with self._lock:
            return self._book and self._view(self._book)

    def layout(self, index: int) -> SheetLayout:
        with self._lock:
            sheet = self._sheet(index)
            book = self._open_book()
            layout = sheet_layout(sheet, measure(book.info.normal_font), book.drawings(index))
            note, protection = rules_note(book.rules_not_shown(index)), self.protection
            guard, filters = protection.view(book, index), book.filter_views(index)
            return replace(layout, rules_note=note, protection=guard, filters=filters)

    def image(self, part: str) -> tuple[bytes, str]:
        """Una imagen del libro y su tipo. DeskError si la ventana no la puede pintar."""
        with self._lock:
            data = self._open_book().part(part)
        kind = image_type(data) if data is not None else None
        if data is None or kind is None:
            raise DeskError("La suite no puede mostrar esa imagen.")
        return data, kind

    def styles(self) -> list[StyleView]:
        with self._lock:
            return style_views(self._open_book().info)

    def cells(self, index: int, area: Area) -> list[CellView]:
        """Las celdas del área con contenido o con un estilo propio."""
        if _count(area) > MAX_AREA_CELLS:
            raise DeskError("El rango pedido es demasiado grande.")
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            return cell_views(book, sheet, area, book.met_rules(index, area))

    def recalculate(self) -> list[int]:
        """Pone al día las fórmulas. Devuelve en qué hojas cambió algún valor."""
        with self._lock:
            book = self._open_book()
            changed = book.recalculate()
            # Hasta ahora sus reglas no se veían.
            sheets = book.sheets_with_rules()
        return sorted(sheets | {index for index, positions in changed.items() if positions})

    def entry(self, index: int, row: int, column: int) -> CellEntry:
        """Lo que muestra la barra de una celda, listo para editarlo."""
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            is_hidden = self.protection.hides_formula(book, index, (row, column))
            text = "" if is_hidden else typed_text(book, sheet, row, column)
            note = book.why_not_calculated(index, row, column)
            return CellEntry(text, sheet.style_at(row, column), note, is_hidden)

    def edge(self, index: int, row: int, column: int, down: int, right: int) -> Spot:
        """A dónde lleva Ctrl+flecha desde una celda: la ventana no tiene toda la hoja."""
        if (down, right) not in {(1, 0), (-1, 0), (0, 1), (0, -1)}:
            raise DeskError("La dirección pedida no es válida.")
        with self._lock:
            return Spot(*edge_of_data(self._sheet(index), row, column, down, right))

    def summary(self, index: int, area: Area, active: Spot) -> SummaryView:
        """Lo que dice la barra de estado del área, con el formato de la celda activa."""
        with self._lock:
            info, sheet = self._open_book().info, self._sheet(index)
            found = summarize(sheet, area)
            style = info.styles[sheet.style_at(active.row, active.column)]
            total, average = (
                summary_text(value, style, info.uses_1904_dates)
                for value in (found.total, found.average)
            )
            return SummaryView(found.count, average, total)

    def find(self, index: int, text: str) -> Place:
        """A dónde lleva lo escrito en el cuadro de nombres, mirando la hoja index."""
        with self._lock:
            book = self._open_book()
            sheets = book.info.sheets
            try:
                found = find_destination(text, [s.name for s in sheets], book.names(), index)
            except DestinationError as exc:
                raise DeskError(str(exc)) from exc
            sheet = sheets[found.sheet]
            if sheet.visibility is not Visibility.VISIBLE or not sheet.has_cells:
                raise DeskError(f"La hoja «{sheet.name}» está oculta o no tiene celdas.")
            return Place(found.sheet, found.area, found.whole)

    def helps(self) -> HelpsView:
        """Lo que se ofrece al escribir una fórmula. Cambia al insertar o borrar."""
        with self._lock:
            return helps_of(self._open_book())

    def auto_sum(self, index: int, area: Area, active: Spot) -> AutoSummed:
        """Alt+=: propone una suma para la celda o, con un rango con números, las escribe."""
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            found = auto_sum_of(book, index, area, (active.row, active.column))
            if found.is_draft:
                self.protection.check_cells(book, index, found.selection)
                return AutoSummed(found.selection, draft=sum_draft(found.totals[0]))
            contents = {
                (total.row, total.column): (Formula(total.text), None)
                for total in found.totals
                if not adds_the_same(own_formula(sheet, total.row, total.column), total)
            }
            return AutoSummed(found.selection, edited=self._change(book, index, contents))

    def edit(
        self, index: int, row: int, column: int, text: str, check: Check | None = None
    ) -> Edited:
        """EditError si Excel no lo admitiría, o si lo da check al verlo: no queda nada escrito."""
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            self.protection.check_cells(book, index, Area(row, column, row, column))
            if text == typed_text(book, sheet, row, column):
                # Volver a guardar una fórmula igual podría cambiar cómo está escrita.
                if check is not None:
                    check(book)
                return self._edited(book, [], None)
            style = sheet.style_at(row, column)
            uses_1904 = book.info.uses_1904_dates
            found = read_entry(text, book.info.styles[style], date.today(), uses_1904)
            if found.number_format is not None:
                style = book.style_with_format(style, found.number_format)
            if isinstance(found.content, str) and "\n" in found.content:
                style = book.style_with_wrap(style)
            change = book.change_cells(index, {(row, column): (found.content, style)})
            return self._record(book, change, check)

    def clear(self, index: int, area: Area) -> Edited:
        """Borra el contenido del área; los estilos quedan."""
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            self.protection.check_cells(book, index, area)
            filled = {
                (row, column): (None, None)
                for row, column, cell in sheet.cells_in(area)
                if cell.value is not None or cell.formula is not None
            }
            return self._change(book, index, filled)

    def format_choices(self) -> FormatChoices:
        with self._lock:
            return FormatChoices(NUMBER_CHOICES, self._open_book().info.palette.theme_shades())

    def format(self, index: int, area: Area, change: FormatChange) -> Edited:
        """Cambia el formato del área. EditError si el cambio no es válido."""
        with self._lock:
            return self._format(index, area, change)

    def change_decimals(self, index: int, area: Area, active: Spot, step: int) -> Edited:
        """
        Pone en toda el área el formato de la celda activa, con un decimal más o uno menos. Sin
        cambio si ese formato no los tiene.
        """
        with self._lock:
            book, sheet = self._open_book(), self._sheet(index)
            row, column = active.row, active.column
            style = book.info.styles[sheet.style_at(row, column)]
            views = cell_views(book, sheet, Area(row, column, row, column), {})
            shown = views[0].text if views and views[0].kind == "number" else None
            code = with_decimals(format_code(style), step, shown)
            if code is None:
                return self._edited(book, [], None)
            return self._format(index, area, FormatChange(number_format=code))

    def merge(self, index: int, area: Area, kind: Merge) -> Edited:
        """Combina o separa el área. EditError si Excel no lo admitiría."""
        if _count(area) > MAX_FORMAT_CELLS:
            raise DeskError("Son demasiadas celdas: se combinan hasta 100 000.")
        with self._lock:
            book = self._open_book()
            self._sheet(index)
            return self._record(book, book.merge_cells(index, area, kind))

    def change_lines(self, index: int, shift: Shift) -> Edited:
        """Inserta o borra filas o columnas. EditError si Excel no lo dejaría."""

        def order(book: OpenWorkbook) -> tuple[OpenWorkbook, StructureChange]:
            self.protection.check_shift(book, index, shift)
            return change_lines(book, index, shift)

        return self.restructure(index, order)

    def add_sheet(self, index: int) -> Edited:
        """Pone una hoja vacía antes de la que está en index, o al final."""
        with self._lock:
            book = self._open_book()
            if not 0 <= index <= len(book.info.sheets):
                raise DeskError("El libro no tiene esa hoja.")
            return self._restructure(*add_sheet(book, index))

    def remove_sheet(self, index: int) -> Edited:
        return self.restructure(index, lambda book: remove_sheet(book, index))

    def rename_sheet(self, index: int, name: str) -> Edited:
        return self.restructure(index, lambda book: rename_sheet(book, index, name))

    def move_sheet(self, index: int, before: int) -> Edited:
        """Pone la hoja antes de la que está en before, o al final."""
        with self._lock:
            self._sheet(index)
            book = self._open_book()
            if not 0 <= before <= len(book.info.sheets):
                raise DeskError("El libro no tiene esa hoja.")
            return self._restructure(*move_sheet(book, index, before))

    def copy_sheet(self, index: int) -> Edited:
        return self.restructure(index, lambda book: copy_sheet(book, index))

    def show_sheet(self, index: int, visible: bool) -> Edited:
        return self.restructure(index, lambda book: show_sheet(book, index, visible))

    def paint_tab(self, index: int, color: str | None) -> Edited:
        """color va en RRGGBB; None lo quita."""
        return self.restructure(index, lambda book: paint_tab(book, index, color))

    def annotations(self, index: int) -> AnnotationsView:
        """Las notas y los enlaces de una hoja."""
        with self._lock:
            self._sheet(index)
            book = self._open_book()
            view = annotations_view(book.annotations, index, book.info, self._author)
            why = self.protection.why_not(book, index, Permission.OBJECTS)
            return replace(view, locked=view.locked or why)

    def write_note(self, index: int, spot: Spot, text: str) -> Edited:
        """Pone ese texto en la nota de una celda; si no tiene, le hace una."""
        with self._lock:
            notes = self._notes_to_change(index)
            return self._annotate(notes.write(index, (spot.row, spot.column), text, self._author))

    def remove_notes(self, index: int, area: Area) -> Edited:
        with self._lock:
            return self._annotate(self._notes_to_change(index).remove(index, area))

    def open_link(self, index: int, spot: Spot, shown: str) -> None:
        """Abre con el sistema el enlace de una celda, si aún es la dirección que se mostró."""
        with self._lock:
            self._sheet(index)
            notes = self._open_book().annotations
            address = address_to_open(notes, index, (spot.row, spot.column), shown)
        if not open_address(address):
            raise DeskError("El sistema no tiene con qué abrir esa dirección.")

    def check_sheet(self, index: int) -> None:
        """DeskError si el libro abierto no tiene esa hoja."""
        with self._lock:
            self._sheet(index)

    def read[T](self, index: int, order: Callable[[OpenWorkbook], T]) -> T:
        """Lo que order lee del libro, sin que nada lo cambie mientras tanto."""
        with self._lock:
            self._sheet(index)
            return order(self._open_book())

    def change(self, index: int, order: Callable[[OpenWorkbook], Change]) -> Edited:
        """Hace en esa hoja el cambio de order, que se puede deshacer."""
        with self._lock:
            self._sheet(index)
            book = self._open_book()
            return self._record(book, order(book))

    def restructure(
        self,
        index: int,
        order: Callable[[OpenWorkbook], tuple[OpenWorkbook, StructureChange | None]],
    ) -> Edited:
        """Cambia el libro por el que da order. Se puede deshacer."""
        with self._lock:
            self._sheet(index)
            return self._restructure(*order(self._open_book()))

    def undo(self) -> Edited:
        with self._lock:
            book, history = self._open_book(), self._history
            if not history.done:
                return self._edited(book, [], None)
            change = history.done[-1]
            if isinstance(change, StructureChange):
                self._book = step_back(book, change)
                history.undone.append(history.done.pop())
                area = change.area_before or change.area
                return self._restructured(change.sheet_before, area)
            if isinstance(change, NoteChange):
                book.annotations.undo(change)
                history.undone.append(history.done.pop())
                return self._annotated(book, change)
            edited = self._put(book, change, change.before)
            history.undone.append(history.done.pop())
            return self._edited(book, edited, change)

    def redo(self) -> Edited:
        with self._lock:
            book, history = self._open_book(), self._history
            if not history.undone:
                return self._edited(book, [], None)
            change = history.undone[-1]
            if isinstance(change, StructureChange):
                self._book = step_forward(book, change)
                history.done.append(history.undone.pop())
                return self._restructured(change.sheet, change.area)
            if isinstance(change, NoteChange):
                book.annotations.redo(change)
                history.done.append(history.undone.pop())
                return self._annotated(book, change)
            edited = self._put(book, change, change.after)
            history.done.append(history.undone.pop())
            return self._edited(book, edited, change)

    def save(self, index: int = 0) -> EditState:
        with self._lock:
            book = self._open_book()
            if self._is_new:
                raise DeskError(f"{book.path.stem} aún no tiene archivo. Usa Guardar como.")
            self._sheet(index)
            book.save(index)
            self._on_change(book.has_changes)
            return self._state(book)

    def save_as(self, path: Path, index: int = 0, text: TextFormat | None = None) -> BookView:
        """El libro abierto pasa a ser el de path. Lo que se podía deshacer sigue ahí."""
        with self._lock:
            book = self._open_book()
            book.save_as(path, overwrite=True, index=index, wanted=text)
            self._is_new = False
            self._on_change(book.has_changes)
            return self._view(book)

    def draft(self) -> Draft | None:
        """El libro con sus cambios, o None si no hay nada sin guardar."""
        with self._lock:
            book = self._book
            if book is None or not book.has_changes:
                return None
            path = book.path if self._is_new else book.path.absolute()
            return Draft(book.current_package(), path, book.on_disk)

    def backup(self) -> BackupView | None:
        """El respaldo que hay junto al libro abierto, si lo hay."""
        with self._lock:
            book = self._open_book()
            if self._is_new:
                return None
            path = backup_path(book.path.resolve())
        try:
            saved_at = datetime.fromtimestamp(path.stat().st_mtime)
        except OSError:
            return None
        return BackupView(path.name, saved_at.isoformat(timespec="seconds"))

    def restore_backup(self, index: int) -> Edited:
        """Trae al libro abierto lo que tiene su respaldo. En el disco no cambia nada aún."""
        with self._lock:
            self._sheet(index)
            book = self._open_book()
            if self._is_new:
                raise DeskError("El libro aún no tiene respaldo: se crea al guardar cambios.")
            return self._restructure(*restore(book, book.read_backup(), index))

    def _format(self, index: int, area: Area, change: FormatChange) -> Edited:
        is_whole = has_whole_columns(area) or has_whole_rows(area)
        if _count(area) > MAX_FORMAT_CELLS and not is_whole:
            raise DeskError("Son demasiadas celdas: el formato se cambia hasta en 100 000.")
        book = self._open_book()
        self._sheet(index)
        self.protection.check_allowed(book, index, Permission.FORMAT_CELLS)
        made = book.format_cells(index, area, change)
        if made.is_empty:
            return self._edited(book, [], None)
        self._history.add(made)
        return self._edited(book, [index], made)

    def _change(self, book: OpenWorkbook, index: int, contents: dict) -> Edited:
        return self._record(book, book.change_cells(index, contents))

    def _record(self, book: OpenWorkbook, change: Change, check: Check | None = None) -> Edited:
        """Recalcula lo que depende de un cambio, lo comprueba y lo anota para deshacer."""
        if change.is_empty:
            return self._edited(book, [], None)
        self.protection.check_change(book, change)
        try:
            sheets = _changed_sheets(book, change.sheet)
        except WorkbookFileError:
            # Si no se pudo calcular, el cambio no queda a medias.
            book.put_back(change.sheet, change.before)
            raise
        try:
            if check is not None:
                check(book)
        except EditError:
            self._put(book, change, change.before)
            raise
        self._history.add(change)
        return self._edited(book, sheets, change)

    def _restructure(self, book: OpenWorkbook, change: StructureChange | None) -> Edited:
        if change is None:
            return self._edited(book, [], None)
        self._book = book
        self._history.add(change)
        forget_old_books(self._history)
        return self._restructured(change.sheet, change.area)

    def _restructured(self, index: int, area: Area | None) -> Edited:
        book = self._open_book()
        sheets = [i for i, sheet in enumerate(book.info.sheets) if sheet.has_cells]
        view = self._view(book)
        self._on_change(book.has_changes)
        return Edited(sheets, index, area, len(book.info.styles), True, view.state, view)

    def _notes_to_change(self, index: int) -> Annotations:
        self._sheet(index)
        self.protection.check_allowed(self._open_book(), index, Permission.OBJECTS)
        return self._open_book().annotations

    def _annotate(self, change: NoteChange | None) -> Edited:
        book = self._open_book()
        if change is None:
            return self._edited(book, [], None)
        self._history.add(change)
        return self._annotated(book, change)

    def _annotated(self, book: OpenWorkbook, change: NoteChange) -> Edited:
        """Ninguna celda cambia: la ventana solo vuelve a pedir las notas de la hoja."""
        edited = self._edited(book, [], None)
        return replace(edited, sheet=change.sheet, area=change.area, annotated=True)

    def _put(self, book: OpenWorkbook, change: Change, snapshot: Snapshot) -> list[int]:
        book.put_back(change.sheet, snapshot)
        return _changed_sheets(book, change.sheet)

    def _edited(self, book: OpenWorkbook, sheets: list[int], change: Change | None) -> Edited:
        styles, state = len(book.info.styles), self._state(book)
        self._on_change(book.has_changes)
        if change is None:
            return Edited(sheets, None, None, styles, False, state)
        area = change.area
        if area is None and change.before.cells:
            rows, columns = zip(*change.before.cells, strict=True)
            area = Area(min(rows), min(columns), max(rows), max(columns))
        # Con lo pegado van notas y enlaces, y las flechas de un filtro van con las medidas.
        annotated = change.before.extras != change.after.extras
        resized = change.resizes or annotated
        return Edited(sheets, change.sheet, area, styles, resized, state, annotated=annotated)

    def _view(self, book: OpenWorkbook) -> BookView:
        return book_view(book, self._state(book), self.protection, is_new=self._is_new)

    def _state(self, book: OpenWorkbook) -> EditState:
        history = self._history
        return EditState(book.has_changes, bool(history.done), bool(history.undone))

    def _open_book(self) -> OpenWorkbook:
        if self._book is None:
            raise DeskError("No hay un libro abierto.")
        return self._book

    def _sheet(self, index: int) -> Sheet:
        book = self._open_book()
        if not 0 <= index < len(book.info.sheets):
            raise DeskError("El libro no tiene esa hoja.")
        return book.sheet(index)


def _count(area: Area) -> int:
    return (area.bottom - area.top + 1) * (area.right - area.left + 1)


def _changed_sheets(book: OpenWorkbook, index: int) -> list[int]:
    """
    Recalcula. Las hojas donde cambió algo, contando la editada y las que tienen formato
    condicional, que puede mirar cualquier celda del libro.
    """
    changed = {i for i, positions in book.recalculate().items() if positions}
    return sorted({index} | changed | book.sheets_with_rules())
