"""Las notas y los enlaces de una hoja como los pinta la ventana, y qué enlace puede abrir."""

from __future__ import annotations

from dataclasses import dataclass

from app.annotations import Annotations
from app.cell_look import RunView, run_views
from domain.annotations.links import Link, LinkKind, link_at
from domain.annotations.notes import NEW_SIZE, Note
from domain.sheets.colors import Palette
from domain.sheets.drawings import Corner
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle, Font

# La letra con que Excel escribe las notas. La usa el tramo que no dice la suya.
_NOTE_STYLE = CellStyle(font=Font(name="Tahoma", size=9.0))
_DEFAULT_FILL = "#ffffe1"


@dataclass(frozen=True, slots=True)
class NoteView:
    """
    Una nota y su caja. size va en píxeles; start y end son sus esquinas en la hoja, o None si el
    archivo no las dice y la caja va junto a su celda.
    """

    row: int
    column: int
    author: str
    runs: list[RunView]
    fill: str
    always_shown: bool
    size: tuple[int, int]
    start: Corner | None
    end: Corner | None


@dataclass(frozen=True, slots=True)
class LinkView:
    """Un enlace y sus celdas. kind es web, place (un sitio del libro) u other (no se abre)."""

    area: Area
    address: str
    kind: str
    tip: str


@dataclass(frozen=True, slots=True)
class AnnotationsView:
    """author firma las notas nuevas; locked dice por qué no se pueden cambiar las de la hoja."""

    notes: list[NoteView]
    links: list[LinkView]
    author: str
    locked: str | None


def annotations_view(
    annotations: Annotations, index: int, palette: Palette, author: str
) -> AnnotationsView:
    found = annotations.of_sheet(index)
    return AnnotationsView(
        [_note(note, palette) for note in found.notes],
        [_link(link) for link in found.links],
        author,
        found.locked,
    )


def address_to_open(annotations: Annotations, index: int, spot: tuple[int, int], shown: str) -> str:
    """
    La dirección del enlace de una celda, para dársela al sistema. shown es la que vio quien
    aceptó abrirla: si no es la del libro, o no es una página ni un correo, EditError.
    """
    link = link_at(annotations.of_sheet(index).links, *spot)
    if link is None or link.address != shown:
        raise EditError("El enlace de la celda ya no es el que se mostró.")
    if link.kind is not LinkKind.WEB:
        raise EditError("La suite solo abre páginas web y correos.")
    return link.address


def _note(note: Note, palette: Palette) -> NoteView:
    box = note.box
    start, end = box.corners if box and box.corners else (None, None)
    return NoteView(
        row=note.row,
        column=note.column,
        author=note.author,
        runs=run_views(note.runs, _NOTE_STYLE, palette),
        fill=box.fill if box else _DEFAULT_FILL,
        always_shown=box.always_shown if box else False,
        size=box.size if box and box.size else NEW_SIZE,
        start=start,
        end=end,
    )


def _link(link: Link) -> LinkView:
    return LinkView(link.area, link.address, link.kind.value, link.tip)
