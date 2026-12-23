"""
Lo que una hoja lleva después de sus celdas: enlaces, márgenes, dibujos. Se lee y se cambia aparte
porque las celdas ocupan casi toda la parte y aquí no hacen falta.
"""

from __future__ import annotations

import re
from dataclasses import replace

from domain.sheets.history import SheetExtras
from services.ooxml.package import Package, PackageError
from services.ooxml.relations import relations_part
from services.ooxml.structure.sheet_order import insert_in_order
from services.ooxml.xml_names import DOC_REL
from services.ooxml.xml_tree import Node, Tree, new_node, parse_tree

_RX_OPENING = re.compile(rb"""<((?:[\w.-]+:)?)worksheet(?:[^"'>]|"[^"]*"|'[^']*')*>""")
_RX_RELATION_PREFIX = re.compile(rb"xmlns:([\w.-]+)\s*=\s*[\"']" + re.escape(DOC_REL.encode()))
# Lo que la norma pone después de legacyDrawing (ECMA-376, parte 1, 18.3.1.99). Los controles y
# los objetos incrustados van a veces dentro de un AlternateContent.
_AFTER_LEGACY = frozenset(
    ("legacyDrawingHF", "drawingHF", "picture", "oleObjects", "controls", "webPublishItems")
    + ("tableParts", "extLst", "AlternateContent")
)


def read_tail(data: bytes) -> Tree:
    """La hoja sin nada de lo que hay hasta sus celdas."""
    opening, end = _split(data)
    return parse_tree(opening + data[end:])


def put_tail(data: bytes, tail: Tree) -> bytes:
    """La hoja con otra cola, que salió de read_tail."""
    opening, end = _split(data)
    return data[:end] + tail.to_bytes()[len(opening) :]


def read_extras(package: Package, sheet_part: str) -> SheetExtras:
    """Lo que hay que guardar de una hoja para volver a dejarla así."""
    data = package.parts[sheet_part].data
    relations = package.parts.get(relations_part(sheet_part))
    return SheetExtras(data[_split(data)[1] :], relations and relations.data)


def put_extras(package: Package, sheet_part: str, extras: SheetExtras) -> Package:
    """
    El libro con la cola de una hoja como estaba. Las combinadas no: van con las celdas, y al
    guardar pueden haber cambiado.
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
    made = Package({**package.parts, sheet_part: replace(part, data=data)})
    if extras.relations is None:
        made.parts.pop(relations, None)
    else:
        made.parts[relations] = replace(made.parts.get(relations, part), data=extras.relations)
    return made


def _split(data: bytes) -> tuple[bytes, int]:
    """La etiqueta que abre la hoja y dónde terminan sus celdas."""
    opening = _RX_OPENING.search(data)
    if opening is None:
        raise PackageError("una hoja no empieza como debe")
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
