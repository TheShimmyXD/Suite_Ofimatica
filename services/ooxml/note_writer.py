"""
Pone, cambia y quita notas en un paquete. Una nota son dos trozos de XML, lo que dice (commentsN.xml)
y su caja (el VML): se mueven enteros, así que vuelve igual lo que la suite no entiende de ellos.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from posixpath import dirname

from domain.annotations.notes import NEW_SIZE, spread_text
from domain.sheets.drawings import Corner
from domain.sheets.references import column_letters, parse_cell
from services.ooxml.annotation_reader import boxes_part, comments_part
from services.ooxml.package import CONTENT_TYPES, Package, PackageError, Part
from services.ooxml.relations import relations_part
from services.ooxml.sheet_tail import add_legacy_drawing, legacy_drawing, put_tail, read_tail
from services.ooxml.structure.parts import (
    declare_part,
    free_part_name,
    put_tree,
    relate,
    remove_part,
    tree_of,
)
from services.ooxml.text_runs import escaped
from services.ooxml.xml_names import MAIN, PKG_REL, PKG_TYPES, unescape
from services.ooxml.xml_splice import drop_prefixed_attribute
from services.ooxml.xml_tree import Node, new_node, parse_tree

_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_COMMENTS_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml"
_VML_TYPE = "application/vnd.openxmlformats-officedocument.vmlDrawing"
_NO_COMMENTS = f'{_HEAD}<comments xmlns="{MAIN[1:-1]}"><authors/><commentList/></comments>'
_NO_RELATIONS = f'{_HEAD}<Relationships xmlns="{PKG_REL[1:-1]}"/>'
_VML_NAMES = (
    'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office"'
    ' xmlns:x="urn:schemas-microsoft-com:office:excel"'
)
_BOX_KIND_ID = "_x0000_t202"
_BOX_KIND = (
    f'<v:shapetype id="{_BOX_KIND_ID}" coordsize="21600,21600" o:spt="202"'
    ' path="m,l,21600r21600,l21600,xe"><v:stroke joinstyle="miter"/>'
    '<v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>'
)
_NO_BOXES = (
    f'<xml {_VML_NAMES}><o:shapelayout v:ext="edit"><o:idmap v:ext="edit" data="@BLOCK@"/>'
    f"</o:shapelayout>{_BOX_KIND}</xml>"
)
# La caja como la escribe Excel 2024 en una nota nueva (2026-12-23).
_BOX = (
    f'<xml {_VML_NAMES}><v:shape id="" type="#{_BOX_KIND_ID}" style=\'position:absolute;'
    f"width:{NEW_SIZE[0] * 0.75:g}pt;height:{NEW_SIZE[1] * 0.75:g}pt;visibility:hidden'"
    ' fillcolor="infoBackground [80]" strokecolor="none [81]" o:insetmode="auto">'
    '<v:fill color2="infoBackground [80]"/><v:shadow color="none [81]" obscured="t"/>'
    "<v:path o:connecttype=\"none\"/><v:textbox style='mso-direction-alt:auto'>"
    "<div style='text-align:left'></div></v:textbox>"
    '<x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/><x:Anchor>@ANCHOR@'
    "</x:Anchor><x:AutoFill>False</x:AutoFill><x:Row>0</x:Row><x:Column>0</x:Column>"
    "</x:ClientData></v:shape></xml>"
)
_LETTER = '<sz val="9"/><color indexed="81"/><rFont val="Tahoma"/><family val="2"/>'
_RX_NAMES = re.compile(rb"""\sxmlns(?::([\w.-]+))?\s*=\s*["']([^"']*)["']""")
_RX_SHAPE_ID = re.compile(r"_x0000_s(\d+)")
# Cada dibujo antiguo numera sus formas en bloques de este tamaño (o:idmap).
_BLOCK = 1024


@dataclass(frozen=True, slots=True)
class SavedNote:
    """
    Una nota fuera de su libro, para ponerla o devolverla. place es su puesto entre las formas del
    dibujo. Los nombres son los prefijos de su parte: en otra pueden querer decir otra cosa.
    """

    author: str
    comment: Node
    comment_names: dict[bytes, bytes]
    shape: Node | None = None
    shape_names: dict[bytes, bytes] | None = None
    place: int | None = None

    @property
    def text(self) -> str:
        return "".join(unescape(node.text) for node, _ in _text_nodes(self.comment))


def new_note(author: str, text: str, corners: tuple[Corner, Corner]) -> SavedNote:
    """Una nota como las que escribe Excel: el nombre de su autor en negrita y, debajo, el texto."""
    start, end = corners
    numbers = [
        number
        for corner in (start, end)
        for number in (corner.column - 1, corner.right, corner.row - 1, corner.down)
    ]
    title = f"<r><rPr><b/>{_LETTER}</rPr><t>{escaped(author)}:</t></r>" if author else ""
    body = ("\n" if author else "") + text
    comments = parse_tree(
        f'<comments xmlns="{MAIN[1:-1]}"><comment ref="A1" authorId="0" shapeId="0"><text>{title}'
        f'<r><rPr>{_LETTER}</rPr><t xml:space="preserve">{escaped(body)}</t></r></text></comment>'
        "</comments>".encode()
    ).root
    anchor = ", ".join(str(round(number)) for number in numbers)
    boxes = parse_tree(_BOX.replace("@ANCHOR@", anchor).encode()).root
    return SavedNote(
        author, comments.children[0], _names(comments), boxes.children[0], _names(boxes)
    )


def with_text(note: SavedNote, text: str) -> SavedNote:
    """La misma nota con otro texto. Cada letra sigue con el formato del tramo donde estaba."""
    comment = note.comment.copy()
    nodes = _text_nodes(comment)
    if not nodes:
        body = comment.find("text")
        if body is None:
            raise PackageError("una nota no tiene dónde poner su texto")
        node = new_node(f"{MAIN}t", f"{body.prefix}t")
        body.append(node)
        nodes = [(node, body)]
    pieces = spread_text([unescape(node.text) for node, _ in nodes], text)
    for (node, holder), piece in zip(nodes, pieces, strict=True):
        if piece:
            _write(node, piece)
        elif holder.local == "r":
            comment.find("text").remove(holder)
        else:
            _write(node, "")
    return replace(note, comment=comment)


def take_note(package: Package, sheet_part: str, spot: tuple[int, int]) -> SavedNote | None:
    """La nota de una celda, sin quitarla; None si no tiene."""
    name = comments_part(package, sheet_part)
    if name is None:
        return None
    root = tree_of(package, name).root
    found = _find_comment(root, spot)
    if found is None:
        return None
    authors = root.find("authors")
    names = [unescape(node.text) for node in authors.children] if authors else []
    number = int(found.get("authorId", "0"))
    note = SavedNote(names[number] if number < len(names) else "", found.copy(), _names(root))
    boxes = boxes_part(package, sheet_part)
    if boxes is None:
        return note
    drawing = tree_of(package, boxes).root
    shape = _find_shape(drawing, spot)
    if shape is None:
        return note
    place = next(i for i, node in enumerate(_shapes(drawing)) if node is shape)
    return replace(note, shape=shape.copy(), shape_names=_names(drawing), place=place)


def put_note(
    package: Package, sheet_part: str, spot: tuple[int, int], note: SavedNote | None
) -> Package:
    """El libro con esa nota en la celda, en lugar de la que tuviera; con None, sin ninguna."""
    package = Package(dict(package.parts))
    _remove(package, sheet_part, spot, keeps_parts=note is not None)
    if note is not None:
        _add_comment(package, sheet_part, spot, note)
        _add_shape(package, sheet_part, spot, note)
    return package


def _remove(package: Package, sheet_part: str, spot: tuple[int, int], *, keeps_parts: bool) -> None:
    """Sin notas, las partes sobran: Excel también las quita."""
    if name := comments_part(package, sheet_part):
        tree = tree_of(package, name)
        found = _find_comment(tree.root, spot)
        if found is None:
            return
        holder = tree.root.find("commentList")
        holder.remove(found)
        _drop_last_author(tree.root)
        put_tree(package, name, tree)
        if not holder.children and not keeps_parts:
            remove_part(package, sheet_part, name)
    if name := boxes_part(package, sheet_part):
        tree = tree_of(package, name)
        found = _find_shape(tree.root, spot)
        if found is None:
            return
        tree.root.remove(found)
        put_tree(package, name, tree)
        if not _shapes(tree.root) and not keeps_parts:
            part = package.parts[sheet_part]
            tail = read_tail(part.data)
            tail.root.remove(legacy_drawing(tail))
            package.parts[sheet_part] = replace(part, data=put_tail(part.data, tail))
            remove_part(package, sheet_part, name)


def _drop_last_author(root: Node) -> None:
    """
    Quita del final los autores que ya no firman nada. Uno de en medio se queda: quitarlo
    obligaría a renumerar las demás notas.
    """
    authors = root.find("authors")
    used = {node.get("authorId", "0") for node in root.find("commentList").children}
    while authors and authors.children and str(len(authors.children) - 1) not in used:
        authors.remove(authors.children[-1])


def _add_comment(package: Package, sheet_part: str, spot: tuple[int, int], note: SavedNote) -> None:
    name = comments_part(package, sheet_part)
    if name is None:
        name = _new_part(package, sheet_part, "comments.xml", _NO_COMMENTS)
        declare_part(package, name, _COMMENTS_TYPE)
        relate(package, sheet_part, "comments", name)
    tree = tree_of(package, name)
    root = tree.root
    comment = _adopted(note.comment, note.comment_names, _names(root))
    comment.set("ref", f"{column_letters(spot[1])}{spot[0]}")
    comment.set("authorId", str(_author_number(root, note.author)))
    holder = root.find("commentList")
    if holder is None:
        raise PackageError(f"{name} no tiene lista de notas")
    # Excel las escribe por filas y, en cada una, por columnas.
    after = next((node for node in holder.children if _spot_of(node) > spot), None)
    if after is None:
        holder.append(comment)
    else:
        holder.replace(after, [comment, after])
    put_tree(package, name, tree)


def _author_number(root: Node, author: str) -> int:
    authors = root.find("authors")
    if authors is None:
        raise PackageError("las notas no tienen lista de autores")
    names = [unescape(node.text) for node in authors.children]
    if author not in names:
        node = new_node(f"{MAIN}author", f"{authors.prefix}author")
        node.text = author
        authors.append(node)
        names.append(author)
    return names.index(author)


def _add_shape(package: Package, sheet_part: str, spot: tuple[int, int], note: SavedNote) -> None:
    if note.shape is None:
        return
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
    shape = _adopted(note.shape, note.shape_names or {}, _names(root))
    data = _client_data(shape)
    for tag, number in (("Row", spot[0] - 1), ("Column", spot[1] - 1)):
        if (node := data.find(tag)).text.strip() != str(number):
            node.text = str(number)
    if not any(node.get("id") == _BOX_KIND_ID for node in root.children):
        kind = parse_tree(f"<xml {_VML_NAMES}>{_BOX_KIND}</xml>".encode()).root
        root.append(_adopted(kind.children[0], _names(kind), _names(root)))
    others = _shapes(root)
    taken = {node.get("id") for node in others}
    if not _RX_SHAPE_ID.fullmatch(shape.get("id")) or shape.get("id") in taken:
        shape.set("id", _free_shape_id(package, root, taken))
    if note.place is None or note.place >= len(others):
        root.append(shape)
    else:
        root.replace(others[note.place], [shape, others[note.place]])
    put_tree(package, name, tree)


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


def _free_shape_id(package: Package, root: Node, taken: set[str]) -> str:
    """El número que sigue al mayor de un bloque del dibujo; si están llenos, toma otro bloque."""
    numbers = [int(match[1]) for name in taken if (match := _RX_SHAPE_ID.fullmatch(name))]
    idmap = next((node for node in root.walk() if node.local == "idmap"), None)
    blocks = [int(block) for block in re.findall(r"\d+", idmap.get("data"))] if idmap else []
    for block in blocks:
        last = max((n for n in numbers if n // _BLOCK == block), default=block * _BLOCK)
        if (last + 1) // _BLOCK == block:
            return f"_x0000_s{last + 1}"
    block = _free_block(package)
    if idmap is not None:
        idmap.set("data", ",".join(map(str, [*blocks, block])))
    return f"_x0000_s{max([block * _BLOCK, *numbers]) + 1}"


def _adopted(node: Node, own: dict[bytes, bytes], names: dict[bytes, bytes]) -> Node:
    """Una copia del elemento que se entiende igual bajo otra raíz."""
    node = node.copy()
    for prefix, name in own.items():
        if names.get(prefix) == name:
            continue
        if prefix == b"xr":
            # La marca de revisión no sirve en otra parte, que además tendría que declararla.
            node.tag = drop_prefixed_attribute(node.tag, "uid")
        elif prefix != b"mc":
            key = f"xmlns:{prefix.decode()}" if prefix else "xmlns"
            node.set(key, name.decode())
    return node


def _names(root: Node) -> dict[bytes, bytes]:
    """Los prefijos que declara una etiqueta; el vacío es el de los nombres sin prefijo."""
    return {match[1] or b"": match[2] for match in _RX_NAMES.finditer(root.tag)}


def _text_nodes(comment: Node) -> list[tuple[Node, Node]]:
    """Los <t> de una nota, cada uno con el elemento que lo tiene. No los de una guía fonética."""
    body = comment.find("text")
    found = []
    for child in body.children if body else ():
        if child.local == "t":
            found.append((child, body))
        elif child.local == "r" and (node := child.find("t")) is not None:
            found.append((node, child))
    return found


def _write(node: Node, text: str) -> None:
    if text == unescape(node.text):
        return
    node.set("xml:space", "preserve")
    # Vaciarlo le pone cierre propio a un <t/>.
    node.text = ""
    node.items = [escaped(text).encode()]


def _find_comment(root: Node, spot: tuple[int, int]) -> Node | None:
    holder = root.find("commentList")
    nodes = holder.children if holder else ()
    return next((node for node in nodes if _spot_of(node) == spot), None)


def _spot_of(comment: Node) -> tuple[int, int]:
    try:
        return parse_cell(comment.get("ref"))
    except ValueError as exc:
        raise PackageError("una nota no dice bien de qué celda es") from exc


def _shapes(root: Node) -> list[Node]:
    return [node for node in root.children if node.local not in ("shapelayout", "shapetype")]


def _client_data(shape: Node) -> Node | None:
    return next((node for node in shape.walk() if node.local == "ClientData"), None)


def _find_shape(root: Node, spot: tuple[int, int]) -> Node | None:
    for shape in _shapes(root):
        data = _client_data(shape)
        if data is None or data.get("ObjectType") != "Note":
            continue
        row, column = data.find("Row"), data.find("Column")
        if row is None or column is None:
            continue
        if (int(row.text) + 1, int(column.text) + 1) == spot:
            return shape
    return None
