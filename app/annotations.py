"""Las notas y los enlaces del libro abierto: se leen, y las notas se ponen, cambian y quitan."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.book_content import BookContent
from app.sheet_layout import row_pixels
from domain.annotations.links import Link
from domain.annotations.notes import MAX_TEXT, NEW_SIZE, Note, SizeOf, box_pixels, place_box
from domain.sheets.display import column_pixels
from domain.sheets.editing import EditError
from domain.sheets.fonts import measure
from domain.sheets.references import Area
from services.files.workbook_files import WorkbookFileError
from services.ooxml.annotation_reader import has_replies, read_links, read_notes
from services.ooxml.note_writer import put_notes, take_note, take_notes
from services.ooxml.package import Package, PackageError, Part
from services.ooxml.saved_note import SavedNote, new_note, with_box, with_text

Spot = tuple[int, int]
SavedNotes = Mapping[Spot, SavedNote | None]


@dataclass(frozen=True, slots=True)
class NoteChange:
    """
    Un cambio de las notas de una hoja, con la de cada celda antes y después; None es sin nota.
    old_parts y new_parts son las partes del archivo que cambiaron; None, que no estaba.
    """

    sheet: int
    area: Area
    before: SavedNotes
    after: SavedNotes
    old_parts: Mapping[str, Part | None]
    new_parts: Mapping[str, Part | None]


@dataclass(frozen=True, slots=True)
class SheetAnnotations:
    """locked dice por qué no se pueden cambiar las notas de la hoja; None si se puede."""

    notes: tuple[Note, ...] = ()
    links: tuple[Link, ...] = ()
    locked: str | None = None


class Annotations:
    """
    Las notas y los enlaces de un libro. Un cambio de nota va directo al paquete: ninguna fórmula
    puede leerla, así que el motor no se entera.
    """

    def __init__(self, content: BookContent) -> None:
        self._content = content
        # Lo leído, por hoja, y de qué paquete: guardar o pegar también lo cambian por otro.
        self._found: dict[int, SheetAnnotations] = {}
        self._read_from = content.package

    def of_sheet(self, index: int) -> SheetAnnotations:
        if self._read_from is not self._content.package:
            self._found.clear()
            self._read_from = self._content.package
        if index not in self._found:
            self._found[index] = self._read(index)
        return self._found[index]

    def write(self, index: int, spot: Spot, text: str, author: str = "") -> NoteChange | None:
        """
        Pone ese texto en la nota de la celda. Si no tiene, le hace una con el nombre del autor
        en negrita arriba, como Excel, y text la trae entera, con ese nombre. None si no cambia nada.
        """
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if len(text) > MAX_TEXT:
            raise EditError(f"Una nota admite hasta {MAX_TEXT} caracteres.")
        self.check_can_change(index)
        cell = self._whole_cell(index, spot)
        spot = (cell.top, cell.left)
        try:
            old = take_note(self._content.package, self._part(index), spot)
            if old is not None and old.text == text:
                return None
            new = with_text(old or self._blank(index, cell, author), text)
        except PackageError as exc:
            raise self._failure(index, exc) from exc
        return self._change(index, cell, {spot: old}, {spot: new})

    def remove(self, index: int, area: Area) -> NoteChange | None:
        """Quita las notas de las celdas del área. None si no hay ninguna."""
        self.check_can_change(index)
        spots = [
            (note.row, note.column)
            for note in self.of_sheet(index).notes
            if area.contains(Area(note.row, note.column, note.row, note.column))
        ]
        if not spots:
            return None
        try:
            part = self._part(index)
            before = take_notes(self._content.package, part, spots)
        except PackageError as exc:
            raise self._failure(index, exc) from exc
        return self._change(index, area, before, dict.fromkeys(spots))

    def undo(self, change: NoteChange) -> None:
        self._put(change.sheet, change.before, change.new_parts, change.old_parts)

    def redo(self, change: NoteChange) -> None:
        self._put(change.sheet, change.after, change.old_parts, change.new_parts)

    def _change(self, index: int, area: Area, before: SavedNotes, after: SavedNotes) -> NoteChange:
        old = self._content.package
        self._write(index, after)
        new = self._content.package
        names = {
            name
            for name in old.parts.keys() | new.parts.keys()
            if old.parts.get(name) != new.parts.get(name)
        }
        return NoteChange(
            index,
            area,
            before,
            after,
            {name: old.parts.get(name) for name in names},
            {name: new.parts.get(name) for name in names},
        )

    def _put(
        self,
        index: int,
        notes: SavedNotes,
        current: Mapping[str, Part | None],
        wanted: Mapping[str, Part | None],
    ) -> None:
        """
        Vuelve a poner unas notas. Si sus partes siguen como las dejó el cambio, se ponen las del
        otro lado y el libro queda idéntico; si no (se guardó en medio), se escriben de nuevo.
        """
        parts = self._content.package.parts
        if any(parts.get(name) != part for name, part in current.items()):
            self._write(index, notes)
            return
        kept = {name: wanted.get(name, part) for name, part in {**parts, **wanted}.items()}
        self._content.package = Package({name: part for name, part in kept.items() if part})

    def saved(self, index: int, notes: Sequence[Note]) -> dict[Spot, SavedNote]:
        """Esas notas de una hoja como están en el archivo, para ponerlas en otro sitio."""
        spots = [(note.row, note.column) for note in notes]
        try:
            found = take_notes(self._content.package, self._part(index), spots)
        except PackageError as exc:
            raise self._failure(index, exc) from exc
        return {spot: note for spot, note in found.items() if note is not None}

    def box_size(self, index: int, note: Note) -> tuple[int, int]:
        """El tamaño en píxeles de la caja de una nota de la hoja."""
        if note.box is None:
            return NEW_SIZE
        if note.box.corners is None:
            return note.box.size or NEW_SIZE
        return box_pixels(note.box.corners, *self._sizes(index))

    def boxed(self, index: int, spot: Spot, note: SavedNote, size: tuple[int, int]) -> SavedNote:
        """La nota con su caja, de ese tamaño, donde la pondría Excel si fuera de esa celda."""
        cell = self._whole_cell(index, spot)
        return with_box(note, place_box(cell, *self._sizes(index), size))

    def with_notes(self, index: int, package: Package, notes: SavedNotes) -> Package:
        """El paquete con esas notas en una hoja. No es todavía el del libro."""
        try:
            return put_notes(package, self._part(index), notes)
        except PackageError as exc:
            raise self._failure(index, exc) from exc

    def _write(self, index: int, notes: SavedNotes) -> None:
        self._content.package = self.with_notes(index, self._content.package, notes)

    def _read(self, index: int) -> SheetAnnotations:
        if not self._content.info.sheets[index].has_cells:
            return SheetAnnotations(locked="Una hoja de gráfico no tiene celdas.")
        package, part = self._content.package, self._part(index)
        try:
            locked = None
            if has_replies(package, part):
                locked = "La hoja tiene comentarios con respuestas, y la suite aún no los cambia."
            return SheetAnnotations(read_notes(package, part), read_links(package, part), locked)
        except PackageError as exc:
            raise self._failure(index, exc) from exc

    def _blank(self, index: int, cell: Area, author: str) -> SavedNote:
        """La nota nueva de una celda, con su caja donde la pone Excel."""
        return new_note(author, "", place_box(cell, *self._sizes(index)))

    def _sizes(self, index: int) -> tuple[SizeOf, SizeOf]:
        """Cuánto miden en píxeles cada fila y cada columna de una hoja."""
        sheet, font = self._content.sheet(index), measure(self._content.info.normal_font)
        return (
            lambda row: row_pixels(sheet, row, font),
            lambda column: column_pixels(sheet, column, font),
        )

    def _whole_cell(self, index: int, spot: Spot) -> Area:
        """La celda, o la combinada que la tapa: la nota va en la primera."""
        cell = Area(*spot, *spot)
        merged = self._content.sheet(index).merged
        return next((area for area in merged if area.contains(cell)), cell)

    def check_can_change(self, index: int) -> None:
        if locked := self.of_sheet(index).locked:
            raise EditError(locked)

    def _part(self, index: int) -> str:
        return self._content.info.sheets[index].part

    def _failure(self, index: int, exc: PackageError) -> WorkbookFileError:
        name = self._content.info.sheets[index].name
        return WorkbookFileError(f"No se pudieron leer o cambiar las notas de {name}: {exc}.")
