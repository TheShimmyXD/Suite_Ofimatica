"""Las propiedades de una hoja (sheetPr), lo único suyo de antes de las celdas que cambia aparte."""

from __future__ import annotations

import re

from services.ooxml.package import PackageError
from services.ooxml.structure.sheet_order import insert_in_order
from services.ooxml.xml_names import MAIN
from services.ooxml.xml_tree import Node, Tree, new_node, parse_tree

_ATTRIBUTES = rb"""(?:[^"'>]|"[^"]*"|'[^']*')*"""
_RX_OPENING = re.compile(rb"<((?:[\w.-]+:)?)worksheet(?=[\s>])" + _ATTRIBUTES + rb">")


def opening_of(data: bytes) -> re.Match[bytes]:
    """La etiqueta que abre la hoja; su primer grupo es el prefijo, con los dos puntos."""
    found = _RX_OPENING.search(data)
    if found is None:
        raise PackageError("una hoja no empieza como debe")
    return found


def read_head(data: bytes) -> bytes:
    """El sheetPr de la hoja como está escrito; vacío si no tiene."""
    start, end = _place(data)
    return data[start:end]


def put_head(data: bytes, head: bytes) -> bytes:
    """La hoja con otro sheetPr; vacío lo quita."""
    start, end = _place(data)
    return data[:start] + head + data[end:]


def with_fit(data: bytes, is_fitted: bool) -> bytes:
    """La hoja con el ajuste a páginas puesto o quitado. Lo demás de sus propiedades queda."""
    opening = opening_of(data)
    close = b"</" + opening[1] + b"worksheet>"
    tree = parse_tree(opening[0] + read_head(data) + close)
    if is_fitted:
        _holder(_holder(tree.root, "sheetPr"), "pageSetUpPr").set("fitToPage", "1")
    else:
        _drop_fit(tree)
    return put_head(data, tree.to_bytes()[len(opening[0]) : -len(close)])


def _drop_fit(tree: Tree) -> None:
    """Quita el atributo y, como Excel, lo que quede sin nada."""
    look = tree.root.find("sheetPr")
    page = look and look.find("pageSetUpPr")
    if not look or not page:
        return
    page.set("fitToPage", None)
    if not page.attributes:
        look.remove(page)
    if not look.attributes and not look.children:
        tree.root.remove(look)


def _holder(parent: Node, name: str) -> Node:
    found = parent.find(name)
    if found is None:
        found = new_node(f"{MAIN}{name}", f"{parent.prefix}{name}")
        if name == "sheetPr":
            insert_in_order(parent, found)
        else:
            # Es el último de los que admite sheetPr.
            parent.append(found)
    return found


def _place(data: bytes) -> tuple[int, int]:
    """Dónde empieza y termina sheetPr: si está, es lo primero de la hoja."""
    opening = opening_of(data)
    name = re.escape(opening[1]) + rb"sheetPr"
    whole = re.compile(
        rb"\s*(<"
        + name
        + rb"(?=[\s/>])"
        + _ATTRIBUTES
        + rb"(?:(?<=/)>|(?<!/)>.*?</"
        + name
        + rb"\s*>))",
        re.DOTALL,
    )
    found = whole.match(data, opening.end())
    return found.span(1) if found else (opening.end(), opening.end())
