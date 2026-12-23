"""Las notas que van con lo pegado: cuáles, y dónde queda la caja de cada una."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.annotations import Annotations, Spot
from domain.annotations.notes import Note
from domain.sheets.editing import EditError
from domain.sheets.pasting import Landing
from domain.sheets.references import Area
from services.ooxml.package import Package
from services.ooxml.saved_note import SavedNote

# Con más, la ventana dejaría de responder mientras se pega.
MAX_NOTES = 5_000


@dataclass(frozen=True, slots=True)
class CopiedNote:
    """Una nota copiada y el tamaño de su caja, en píxeles."""

    note: SavedNote
    size: tuple[int, int]


# Por celda de destino; None quita la nota que tenga.
PastedNotes = Mapping[Spot, CopiedNote | None]


def copied_notes(
    annotations: Annotations, source: int, target: int, landings: Sequence[Landing]
) -> PastedNotes:
    """
    Las notas que cambian al pegar de una hoja a otra, o en la misma. Se leen antes de escribir
    nada: lo pegado puede tapar lo copiado. EditError si la suite todavía no puede.
    """
    found: dict[Spot, CopiedNote | None] = {}
    for note in annotations.of_sheet(target).notes:
        if any(landing.target.contains(_cell(note)) for landing in landings):
            found[note.row, note.column] = None
    sources = {landing.source for landing in landings}
    copies = [
        note
        for note in annotations.of_sheet(source).notes
        if any(area.contains(_cell(note)) for area in sources)
    ]
    if len(copies) * len(landings) // max(len(sources), 1) > MAX_NOTES:
        raise EditError("Son demasiadas notas: se pegan hasta 5 000.")
    if copies:
        annotations.check_can_change(source)
    if copies or found:
        annotations.check_can_change(target)
    saved = annotations.saved(source, copies)
    for note in copies:
        spot = note.row, note.column
        if source != target and saved[spot].uses_parts:
            raise EditError("Una nota con una imagen de fondo todavía no se copia a otra hoja.")
        copy = CopiedNote(saved[spot], annotations.box_size(source, note))
        for landing in landings:
            place = landing.moved(_cell(note))
            if place is None:
                continue
            if source == target and (place.top, place.left) == spot:
                # Pegada sobre sí misma no se mueve ni cambia de puesto.
                del found[spot]
            else:
                found[place.top, place.left] = copy
    return found


def with_notes(
    annotations: Annotations, index: int, package: Package, notes: PastedNotes
) -> Package:
    """
    El paquete con esas notas en la hoja. Cada caja conserva su tamaño y va junto a su celda, como
    una nota nueva (Excel, 2026-12-23). La hoja ya tiene lo pegado: de ella salen las medidas.
    """
    placed = {
        spot: copy and annotations.boxed(index, spot, copy.note, copy.size)
        for spot, copy in notes.items()
    }
    return annotations.with_notes(index, package, placed)


def _cell(note: Note) -> Area:
    return Area(note.row, note.column, note.row, note.column)
