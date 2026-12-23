"""
Pone, cambia y quita notas en un paquete. Una nota son dos trozos de XML, lo que dice (commentsN.xml)
y su caja (el VML): se mueven enteros, así que vuelve igual lo que la suite no entiende de ellos.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from posixpath import dirname

from domain.sheets.references import column_letters, parse_cell
from services.ooxml.annotation_reader import boxes_part, comments_part
from services.ooxml.package import CONTENT_TYPES, Package, PackageError, Part
from services.ooxml.relations import relations_part
from services.ooxml.saved_note import (
    BOX_KIND_ID,
    VML_NAMES,
    SavedNote,
    adopted,
    client_data,
    names_of,
)
from services.ooxml.sheet_tail import add_legacy_drawing, legacy_drawing, put_tail, read_tail
from services.ooxml.structure.parts import (
    declare_part,
    free_part_name,
    put_tree,
    relate,
    remove_part,
    tree_of,
)
from services.ooxml.xml_names import MAIN, PKG_REL, PKG_TYPES, unescape
from services.ooxml.xml_tree import Node, new_node, parse_tree

Spot = tuple[int, int]

_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_COMMENTS_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml"
_VML_TYPE = "application/vnd.openxmlformats-officedocument.vmlDrawing"
_NO_COMMENTS = f'{_HEAD}<comments xmlns="{MAIN[1:-1]}"><authors/><commentList/></comments>'
_NO_RELATIONS = f'{_HEAD}<Relationships xmlns="{PKG_REL[1:-1]}"/>'
_BOX_KIND = (
    f'<v:shapetype id="{BOX_KIND_ID}" coordsize="21600,21600" o:spt="202"'
    ' path="m,l,21600r21600,l21600,xe"><v:stroke joinstyle="miter"/>'
    '<v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>'
)
_NO_BOXES = (
    f'<xml {VML_NAMES}><o:shapelayout v:ext="edit"><o:idmap v:ext="edit" data="@BLOCK@"/>'
    f"</o:shapelayout>{_BOX_KIND}</xml>"
)
_RX_SHAPE_ID = re.compile(r"_x0000_s(\d+)")
# Cada dibujo antiguo numera sus formas en bloques de este tamaño (o:idmap).
_BLOCK = 1024


def take_note(package: Package, sheet_part: str, spot: Spot) -> SavedNote | None:
    """La nota de una celda, sin quitarla; None si no tiene."""
    return take_notes(package, sheet_part, [spot])[spot]


def take_notes(
    package: Package, sheet_part: str, spots: Collection[Spot]
) -> dict[Spot, SavedNote | None]:
    """Las notas de esas celdas, sin quitarlas; None en las que no tienen."""
    found: dict[Spot, SavedNote | None] = dict.fromkeys(spots)
    if not found or (name := comments_part(package, sheet_part)) is None:
        return found
    root = tree_of(package, name).root
    authors, own = root.find("authors"), names_of(root)
    names = [unescape(node.text) for node in authors.children] if authors else []
    for node in _comments(root):
        if (spot := _spot_of(node)) in found and found[spot] is None:
            number = int(node.get("authorId", "0"))
            author = names[number] if number < len(names) else ""
            found[spot] = SavedNote(author, node.copy(), own)
    if (boxes := boxes_part(package, sheet_part)) is None:
        return found
    drawing = tree_of(package, boxes).root
    own = names_of(drawing)
    for place, shape in enumerate(_shapes(drawing)):
        note = found.get(_shape_spot(shape))
        if note is not None and note.shape is None:
            found[_shape_spot(shape)] = replace(
                note, shape=shape.copy(), shape_names=own, place=place
            )
    return found


def put_note(package: Package, sheet_part: str, spot: Spot, note: SavedNote | None) -> Package:
    """El libro con esa nota en la celda, en lugar de la que tuviera; con None, sin ninguna."""
    return put_notes(package, sheet_part, {spot: note})


def put_notes(package: Package, sheet_part: str, notes: Mapping[Spot, SavedNote | None]) -> Package:
    """El libro con esas notas, en lugar de las que tuvieran sus celdas; None es sin ninguna."""
    package = Package(dict(package.parts))
    new = {spot: note for spot, note in notes.items() if note is not None}
    _remove(package, sheet_part, set(notes), keeps_parts=bool(new))
    if new:
        _add_comments(package, sheet_part, new)
    if any(note.shape for note in new.values()):
        _add_shapes(package, sheet_part, new)
    return package


def _remove(package: Package, sheet_part: str, spots: set[Spot], *, keeps_parts: bool) -> None:
    """Sin notas, las partes sobran: Excel también las quita."""
    if name := comments_part(package, sheet_part):
        tree = tree_of(package, name)
        found = {
            id(node): spot for node in _comments(tree.root) if (spot := _spot_of(node)) in spots
        }
        if not found:
            return
        spots = set(found.values())
        holder = tree.root.find("commentList")
        holder.items = [item for item in holder.items if id(item) not in found]
        _drop_last_authors(tree.root)
        put_tree(package, name, tree)
        if not holder.children and not keeps_parts:
            remove_part(package, sheet_part, name)
    if name := boxes_part(package, sheet_part):
        tree = tree_of(package, name)
        gone = {id(shape) for shape in _shapes(tree.root) if _shape_spot(shape) in spots}
        if not gone:
            return
        tree.root.items = [item for item in tree.root.items if id(item) not in gone]
        put_tree(package, name, tree)
        if not _shapes(tree.root) and not keeps_parts:
            part = package.parts[sheet_part]
            tail = read_tail(part.data)
            tail.root.remove(legacy_drawing(tail))
            package.parts[sheet_part] = replace(part, data=put_tail(part.data, tail))
            remove_part(package, sheet_part, name)


def _drop_last_authors(root: Node) -> None:
    """
    Quita del final los autores que ya no firman nada. Uno de en medio se queda: quitarlo
    obligaría a renumerar las demás notas.
    """
    authors = root.find("authors")
    used = {node.get("authorId", "0") for node in _comments(root)}
    while authors and authors.children and str(len(authors.children) - 1) not in used:
        authors.remove(authors.children[-1])


def _add_comments(package: Package, sheet_part: str, notes: Mapping[Spot, SavedNote]) -> None:
    name = comments_part(package, sheet_part)
    if name is None:
        name = _new_part(package, sheet_part, "comments.xml", _NO_COMMENTS)
        declare_part(package, name, _COMMENTS_TYPE)
        relate(package, sheet_part, "comments", name)
    tree = tree_of(package, name)
    root = tree.root
    names = names_of(root)
    new = []
    for spot, note in sorted(notes.items(), key=lambda item: item[0], reverse=True):
        comment = adopted(note.comment, note.comment_names, names)
        comment.set("ref", f"{column_letters(spot[1])}{spot[0]}")
        new.append((spot, comment, note.author))
    numbers = _author_numbers(root, [author for *_, author in reversed(new)])
    for _, comment, author in new:
        comment.set("authorId", str(numbers[author]))
    holder = root.find("commentList")
    if holder is None:
        raise PackageError(f"{name} no tiene lista de notas")
    # Excel las escribe por filas y, en cada una, por columnas.
    items: list[Node | bytes] = []
    for item in holder.items:
        while new and isinstance(item, Node) and _spot_of(item) > new[-1][0]:
            items.append(new.pop()[1])
        items.append(item)
    holder.items = items
    for _, comment, _ in reversed(new):
        holder.append(comment)
    put_tree(package, name, tree)


def _author_numbers(root: Node, wanted: Sequence[str]) -> dict[str, int]:
    """El número de cada autor en la lista de la parte, donde entran los que falten."""
    authors = root.find("authors")
    if authors is None:
        raise PackageError("las notas no tienen lista de autores")
    numbers: dict[str, int] = {}
    count = 0
    for count, node in enumerate(authors.children, 1):
        numbers.setdefault(unescape(node.text), count - 1)
    for author in wanted:
        if author not in numbers:
            node = new_node(f"{MAIN}author", f"{authors.prefix}author")
            node.text = author
            authors.append(node)
            numbers[author] = count
            count += 1
    return numbers


def _add_shapes(package: Package, sheet_part: str, notes: Mapping[Spot, SavedNote]) -> None:
    name = boxes_part(package, sheet_part)
    if name is None:
        text = _NO_BOXES.replace("@BLOCK@", str(_free_block(package)))
        name = _new_part(package, sheet_part, "drawings/vmlDrawing.vml", text)
        _declare_vml(package)
        relation = relate(package, sheet_part, "vmlDrawing", name)
        part = package.parts[sheet_part]
        tail = read_tail(part.data)
        add_legacy_drawing(tail, relation)
        package.parts[sheet_part] = replace(part, data=put_tail(part.data, tail))
    tree = tree_of(package, name)
    root = tree.root
    if not any(node.get("id") == BOX_KIND_ID for node in root.children):
        kind = parse_tree(f"<xml {VML_NAMES}>{_BOX_KIND}</xml>".encode()).root
        root.append(adopted(kind.children[0], names_of(kind), names_of(root)))
    ids, others, names = _ShapeIds(package, root), _shapes(root), names_of(root)
    for spot, note in _in_place(notes):
        if note.shape is None:
            continue
        shape = adopted(note.shape, note.shape_names or {}, names)
        _name_cell(shape, spot)
        shape.set("id", ids.for_shape(shape.get("id")))
        if note.place is None or note.place >= len(others):
            root.append(shape)
            others.append(shape)
        else:
            root.replace(others[note.place], [shape, others[note.place]])
            others.insert(note.place, shape)
    put_tree(package, name, tree)


def _in_place(notes: Mapping[Spot, SavedNote]) -> list[tuple[Spot, SavedNote]]:
    """
    De la primera caja del dibujo a la última: así cada una vuelve a su puesto. Las que no
    tienen puesto van al final, por filas, como las pega Excel.
    """
    return sorted(
        notes.items(), key=lambda item: (item[1].place is None, item[1].place or 0, item[0])
    )


def _name_cell(shape: Node, spot: Spot) -> None:
    data = client_data(shape)
    for tag, number in (("Row", spot[0] - 1), ("Column", spot[1] - 1)):
        if (node := data.find(tag)).text.strip() != str(number):
            node.text = str(number)


def _new_part(package: Package, sheet_part: str, name: str, text: str) -> str:
    """Una parte nueva en xl/, y el archivo de relaciones de la hoja si no lo tiene."""
    model = package.parts[sheet_part]
    relations = relations_part(sheet_part)
    if relations not in package.parts:
        package.parts[relations] = replace(model, data=_NO_RELATIONS.encode())
    folder = dirname(dirname(sheet_part))
    name = free_part_name(package, f"{folder}/{name}".lstrip("/"))
    package.parts[name] = Part(text.encode(), model.date_time, model.compress_type)
    return name


def _declare_vml(package: Package) -> None:
    """El dibujo antiguo se declara por su extensión, una vez para todo el libro."""
    tree = tree_of(package, CONTENT_TYPES)
    root = tree.root
    if any(node.get("Extension").lower() == "vml" for node in root.children):
        return
    node = new_node(
        f"{PKG_TYPES}Default", f"{root.prefix}Default", Extension="vml", ContentType=_VML_TYPE
    )
    if root.children:
        root.replace(root.children[0], [node, root.children[0]])
    else:
        root.append(node)
    put_tree(package, CONTENT_TYPES, tree)


def _free_block(package: Package) -> int:
    """Un bloque de números que ningún dibujo antiguo del libro use."""
    used = {0}
    for name in package.parts:
        if name.endswith(".vml"):
            for node in tree_of(package, name).root.walk():
                if node.local == "idmap":
                    used |= {int(number) for number in re.findall(r"\d+", node.get("data"))}
    return max(used) + 1


class _ShapeIds:
    """
    Los números de las formas de un dibujo. Uno nuevo es el que sigue al mayor de un bloque del
    dibujo; si están llenos, toma otro bloque.
    """

    def __init__(self, package: Package, root: Node) -> None:
        self._package = package
        self._taken = {node.get("id") for node in _shapes(root)}
        self._idmap = next((node for node in root.walk() if node.local == "idmap"), None)
        text = self._idmap.get("data") if self._idmap else ""
        self._last = {int(block): int(block) * _BLOCK for block in re.findall(r"\d+", text)}
        for name in self._taken:
            if match := _RX_SHAPE_ID.fullmatch(name):
                block = int(match[1]) // _BLOCK
                self._last[block] = max(self._last.get(block, 0), int(match[1]))
        self._blocks = [int(block) for block in re.findall(r"\d+", text)]

    def for_shape(self, name: str) -> str:
        """El que trae la forma, si nadie lo usa y es de este dibujo; si no, uno libre."""
        match = _RX_SHAPE_ID.fullmatch(name)
        is_own = match and (not self._blocks or int(match[1]) // _BLOCK in self._blocks)
        if not is_own or name in self._taken:
            name = self._free()
        self._taken.add(name)
        if match := _RX_SHAPE_ID.fullmatch(name):
            block = int(match[1]) // _BLOCK
            self._last[block] = max(self._last.get(block, 0), int(match[1]))
        return name

    def _free(self) -> str:
        for block in self._blocks:
            if (self._last[block] + 1) // _BLOCK == block:
                return f"_x0000_s{self._last[block] + 1}"
        block = max([_free_block(self._package), *(last + 1 for last in self._last)])
        self._blocks.append(block)
        if self._idmap is not None:
            self._idmap.set("data", ",".join(map(str, self._blocks)))
        return f"_x0000_s{block * _BLOCK + 1}"


def _comments(root: Node) -> list[Node]:
    holder = root.find("commentList")
    return holder.children if holder else []


def _spot_of(comment: Node) -> Spot:
    try:
        return parse_cell(comment.get("ref"))
    except ValueError as exc:
        raise PackageError("una nota no dice bien de qué celda es") from exc


def _shapes(root: Node) -> list[Node]:
    return [node for node in root.children if node.local not in ("shapelayout", "shapetype")]


def _shape_spot(shape: Node) -> Spot | None:
    """La celda de la nota a la que pertenece una caja; None si no es de una nota."""
    data = client_data(shape)
    if data is None or data.get("ObjectType") != "Note":
        return None
    row, column = data.find("Row"), data.find("Column")
    if row is None or column is None:
        return None
    return int(row.text) + 1, int(column.text) + 1
