"""Lee las notas (commentsN.xml y sus cajas en el VML) y los enlaces de una hoja."""

from __future__ import annotations

import re
from posixpath import basename
from xml.etree.ElementTree import Element

from domain.annotations.links import Link
from domain.annotations.notes import Note, NoteBox
from domain.sheets.cells import TextRun
from domain.sheets.drawings import Corner
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, parse_cell
from services.ooxml.package import Package, PackageError
from services.ooxml.relations import parse_part, read_relations
from services.ooxml.sheet_tail import legacy_drawing, read_tail, relation_of
from services.ooxml.text_runs import read_run
from services.ooxml.xml_names import MAIN, unescape

VML = "{urn:schemas-microsoft-com:vml}"
VML_EXCEL = "{urn:schemas-microsoft-com:office:excel}"
# El color de información de Windows, que es el que Excel le pone a una nota.
DEFAULT_FILL = "#ffffe1"
_COLOR_NAMES = {"infobackground": DEFAULT_FILL, "window": "#ffffff", "white": "#ffffff"}
_RX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_RX_SHORT_COLOR = re.compile(r"#[0-9a-fA-F]{3}")
# Una medida de la caja dentro de su estilo: width:108pt, height:79px.
_RX_SIZE = re.compile(r"(?:^|;)\s*(width|height)\s*:\s*([\d.]+)(pt|px|in)\b")
_PIXELS = {"pt": 96 / 72, "px": 1.0, "in": 96.0}


def comments_part(package: Package, sheet_part: str) -> str | None:
    """La parte con las notas de una hoja, si las tiene."""
    for relation in read_relations(package, sheet_part).values():
        if basename(relation.kind) == "comments" and relation.target in package.parts:
            return relation.target
    return None


def boxes_part(package: Package, sheet_part: str) -> str | None:
    """
    El dibujo antiguo de una hoja, donde están las cajas de sus notas. El de las imágenes del
    encabezado es de la misma clase: los distingue la etiqueta de la hoja que lo nombra.
    """
    part = package.parts.get(sheet_part)
    if part is None or b"legacyDrawing" not in part.data:
        return None
    node = legacy_drawing(read_tail(part.data))
    relation = node and read_relations(package, sheet_part).get(relation_of(node))
    return relation.target if relation and relation.target in package.parts else None


def has_replies(package: Package, sheet_part: str) -> bool:
    """Si la hoja tiene comentarios con respuestas: su nota es solo una copia para Excel viejo."""
    relations = read_relations(package, sheet_part).values()
    return any(basename(relation.kind) == "threadedComment" for relation in relations)


def read_notes(package: Package, sheet_part: str) -> tuple[Note, ...]:
    """Las notas de una hoja, en el orden del archivo."""
    name = comments_part(package, sheet_part)
    if name is None:
        return ()
    root = parse_part(package, name)
    authors = [unescape(item.text or "") for item in root.iterfind(f"{MAIN}authors/{MAIN}author")]
    boxes = _read_boxes(package, boxes_part(package, sheet_part))
    notes = []
    for item in root.iterfind(f"{MAIN}commentList/{MAIN}comment"):
        try:
            spot = parse_cell(item.get("ref", ""))
            author = int(item.get("authorId", "0"))
        except ValueError as exc:
            raise PackageError(f"una nota de {name} no dice bien de qué celda es") from exc
        writer = authors[author] if 0 <= author < len(authors) else ""
        notes.append(Note(*spot, writer, _read_runs(item), boxes.get(spot)))
    return tuple(notes)


def _read_runs(comment: Element) -> tuple[TextRun, ...]:
    body = comment.find(f"{MAIN}text")
    runs = []
    for piece in () if body is None else body:
        if piece.tag == f"{MAIN}t":
            runs.append(TextRun(unescape(piece.text or "")))
        elif piece.tag == f"{MAIN}r":
            text = unescape(piece.findtext(f"{MAIN}t", ""))
            runs.append(read_run(text, piece.find(f"{MAIN}rPr")))
    return tuple(run for run in runs if run.text)


def _read_boxes(package: Package, name: str | None) -> dict[tuple[int, int], NoteBox]:
    """Las cajas por celda. Un dibujo que no se deja leer no esconde lo que dicen las notas."""
    if name is None:
        return {}
    try:
        root = parse_part(package, name)
    except PackageError:
        return {}
    found = {}
    for shape in root.iter(f"{VML}shape"):
        data = shape.find(f"{VML_EXCEL}ClientData")
        if data is None or data.get("ObjectType") != "Note":
            continue
        try:
            row, column = (int(data.findtext(f"{VML_EXCEL}{tag}", "")) for tag in ("Row", "Column"))
        except ValueError:
            continue
        found[row + 1, column + 1] = NoteBox(
            _color(shape.get("fillcolor", "")),
            _is_shown(data),
            _corners(data.findtext(f"{VML_EXCEL}Anchor", "")),
            _size(shape.get("style", "")),
        )
    return found


def _corners(anchor: str) -> tuple[Corner, Corner] | None:
    """Las dos esquinas; None si el ancla falta, como en los libros de openpyxl."""
    try:
        left, x, top, y, right, more_x, bottom, more_y = map(int, anchor.split(","))
    except ValueError:
        return None
    return (
        Corner(_line(top, MAX_ROW), _line(left, MAX_COLUMN), y, x),
        Corner(_line(bottom, MAX_ROW), _line(right, MAX_COLUMN), more_y, more_x),
    )


def _size(style: str) -> tuple[int, int] | None:
    """El ancho y el alto que dice el estilo de la caja, en píxeles."""
    found = {name: round(float(size) * _PIXELS[u]) for name, size, u in _RX_SIZE.findall(style)}
    return (found["width"], found["height"]) if len(found) == 2 else None


def _line(index: int, size: int) -> int:
    return min(max(index, 0) + 1, size)


def _is_shown(data: Element) -> bool:
    mark = data.find(f"{VML_EXCEL}Visible")
    return mark is not None and (mark.text or "").strip().lower() not in ("false", "f")


def _color(text: str) -> str:
    """Un color del VML: '#ffffe1', '#ff0' o un nombre, a veces con su número entre corchetes."""
    word = text.split("[")[0].strip().lower()
    if _RX_COLOR.fullmatch(word):
        return word
    if _RX_SHORT_COLOR.fullmatch(word):
        return "#" + "".join(letter * 2 for letter in word[1:])
    return _COLOR_NAMES.get(word, DEFAULT_FILL)


def read_links(package: Package, sheet_part: str) -> tuple[Link, ...]:
    """Los enlaces de una hoja. Los que hace la función HYPERLINK no están aquí."""
    part = package.parts.get(sheet_part)
    if part is None or b"hyperlinks" not in part.data:
        return ()
    holder = read_tail(part.data).root.find("hyperlinks")
    if holder is None:
        return ()
    relations = read_relations(package, sheet_part)
    found = []
    for item in holder.children:
        relation = relations.get(relation_of(item))
        try:
            area = Area.parse(item.get("ref", ""))
        except ValueError as exc:
            raise PackageError(f"un enlace de {sheet_part} no dice bien sus celdas") from exc
        target = relation.target if relation and relation.external else ""
        place, tip = item.get("location"), item.get("tooltip")
        if target or place:
            found.append(Link(area, target, place, tip))
    return tuple(found)
