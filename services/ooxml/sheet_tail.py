"""
Lo que una hoja lleva después de sus celdas: enlaces, márgenes, dibujos. Se lee y se cambia aparte
porque las celdas ocupan casi toda la parte y aquí no hacen falta.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from domain.sheets.history import SheetExtras
from services.ooxml.package import CONTENT_TYPES, Package, PackageError
from services.ooxml.relations import relations_part
from services.ooxml.sheet_head import opening_of, put_head, read_head
from services.ooxml.structure.sheet_order import insert_in_order
from services.ooxml.xml_names import DOC_REL
from services.ooxml.xml_tree import Node, Tree, new_node, parse_tree

_RX_RELATION_PREFIX = re.compile(rb"xmlns:([\w.-]+)\s*=\s*[\"']" + re.escape(DOC_REL.encode()))
# Lo que la norma pone después de legacyDrawing (ECMA-376, parte 1, 18.3.1.99). Los controles y
# los objetos incrustados van a veces dentro de un AlternateContent.
_AFTER_LEGACY = frozenset(
    ("legacyDrawingHF", "drawingHF", "picture", "oleObjects", "controls", "webPublishItems")
    + ("tableParts", "extLst", "AlternateContent")
)
AFTER_DRAWING = _AFTER_LEGACY | {"legacyDrawing"}


def read_tail(data: bytes) -> Tree:
    """La hoja sin nada de lo que hay hasta sus celdas."""
    opening, end = _split(data)
    return parse_tree(opening + data[end:])


def put_tail(data: bytes, tail: Tree) -> bytes:
    """La hoja con otra cola, que salió de read_tail."""
    opening, end = _split(data)
    return data[:end] + tail.to_bytes()[len(opening) :]


def changed_extras(old: Package, new: Package, sheet_part: str) -> tuple[SheetExtras, SheetExtras]:
    """Lo que hay que guardar de una hoja que cambió para dejarla como en old y como en new."""
    known = (sheet_part, relations_part(sheet_part), CONTENT_TYPES)
    names = [
        name
        for name in old.parts.keys() | new.parts.keys()
        if name not in known and old.parts.get(name) != new.parts.get(name)
    ]
    has_types = old.parts[CONTENT_TYPES] != new.parts[CONTENT_TYPES]
    before, after = (_read_extras(package, sheet_part, names, has_types) for package in (old, new))
    heads = [read_head(package.parts[sheet_part].data) for package in (old, new)]
    if heads[0] != heads[1]:
        before, after = replace(before, head=heads[0]), replace(after, head=heads[1])
    return before, after


def _read_extras(
    package: Package, sheet_part: str, names: Sequence[str], has_types: bool
) -> SheetExtras:
    data = package.parts[sheet_part].data
    relations = package.parts.get(relations_part(sheet_part))
    return SheetExtras(
        data[_split(data)[1] :],
        relations and relations.data,
        {name: part.data if (part := package.parts.get(name)) else None for name in names},
        package.parts[CONTENT_TYPES].data if has_types else None,
    )


def put_extras(package: Package, sheet_part: str, extras: SheetExtras) -> Package:
    """
    El libro con la cola de una hoja como estaba, y con las partes que el cambio tocó. Las
    combinadas no: van con las celdas, y al guardar pueden haber cambiado.
    """
    part, relations = package.parts[sheet_part], relations_part(sheet_part)
    opening, end = _split(part.data)
    data = part.data[:end] + extras.tail
    now, then = read_tail(part.data), read_tail(data)
    merged, old = now.root.find("mergeCells"), then.root.find("mergeCells")
    if (merged and merged.to_bytes()) != (old and old.to_bytes()):
        if old is not None:
            then.root.remove(old)
        if merged is not None:
            insert_in_order(then.root, merged)
        data = put_tail(data, then)
    if extras.head is not None:
        data = put_head(data, extras.head)
    made = Package({**package.parts, sheet_part: replace(part, data=data)})
    if extras.relations is None:
        made.parts.pop(relations, None)
    else:
        made.parts[relations] = replace(made.parts.get(relations, part), data=extras.relations)
    for name, content in extras.parts.items():
        if content is None:
            made.parts.pop(name, None)
        else:
            made.parts[name] = replace(made.parts.get(name, part), data=content)
    if extras.types is not None:
        _put_types(made, extras)
    return made


def _put_types(package: Package, extras: SheetExtras) -> None:
    """
    Declara solo las partes que el cambio puso o quitó: guardar pudo cambiar otras. Si así queda
    lo mismo que había, queda con los mismos bytes.
    """
    part = package.parts[CONTENT_TYPES]
    tree, then = parse_tree(part.data), parse_tree(extras.types)
    wanted = {_declared(node): node for node in then.root.children}
    touched = {f"/{name}".casefold() for name in extras.parts}
    # Una extensión se declara una vez para todas las partes que la usan.
    touched |= {name.rpartition(".")[2].casefold() for name in extras.parts}
    for node in tree.root.children:
        if _declared(node) in touched and _declared(node) not in wanted:
            tree.root.remove(node)
    found = {_declared(node) for node in tree.root.children}
    for name, node in wanted.items():
        if name in touched and name not in found:
            tree.root.append(node)
    same = {_declared(node) for node in tree.root.children} == wanted.keys()
    package.parts[CONTENT_TYPES] = replace(part, data=extras.types if same else tree.to_bytes())


def _declared(node: Node) -> str:
    """La parte o la extensión de la que habla una línea de la lista de tipos."""
    return (node.get("PartName") or node.get("Extension")).casefold()


def _split(data: bytes) -> tuple[bytes, int]:
    """La etiqueta que abre la hoja y dónde terminan sus celdas."""
    opening = opening_of(data)
    close = b"</" + opening[1] + b"sheetData>"
    place = data.find(close, opening.end())
    if place >= 0:
        return opening[0], place + len(close)
    empty = re.compile(rb"<" + re.escape(opening[1]) + rb"sheetData(?:\s[^>]*)?/>")
    found = empty.search(data, opening.end())
    if found is None:
        raise PackageError("una hoja no tiene dónde poner sus celdas")
    return opening[0], found.end()


def legacy_drawing(tail: Tree) -> Node | None:
    """La etiqueta que nombra el dibujo antiguo, donde van las cajas de las notas."""
    return tail.root.find("legacyDrawing")


def relation_of(node: Node) -> str:
    """El identificador de la relación que nombra un elemento."""
    return node.get(f"{DOC_REL}}}id")


def add_legacy_drawing(tail: Tree, relation: str) -> None:
    root = tail.root
    found = _RX_RELATION_PREFIX.search(root.tag)
    prefix = found[1].decode() if found else "r"
    node = new_node(f"{root.name.partition('}')[0]}}}legacyDrawing", f"{root.prefix}legacyDrawing")
    if found is None:
        node.set("xmlns:r", DOC_REL)
    node.set(f"{prefix}:id", relation)
    after = next((child for child in root.children if child.local in _AFTER_LEGACY), None)
    if after is None:
        root.append(node)
    else:
        root.replace(after, [node, after])
