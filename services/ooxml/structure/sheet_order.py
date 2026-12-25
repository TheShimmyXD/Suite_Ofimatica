"""Pone cosas nuevas en una hoja, en el sitio que pide la norma y sin prefijos de otra."""

from __future__ import annotations

import re

from services.ooxml.xml_names import MAIN
from services.ooxml.xml_tree import Node, new_node

# El orden en que la norma pide los hijos de una hoja, hasta donde se agrega algo.
_ORDER = (
    ("sheetPr", "dimension", "sheetViews", "sheetFormatPr", "cols", "sheetData", "sheetCalcPr")
    + ("sheetProtection", "protectedRanges", "scenarios", "autoFilter", "sortState")
    + ("dataConsolidate", "customSheetViews", "mergeCells", "phoneticPr", "conditionalFormatting")
    + ("dataValidations", "hyperlinks", "printOptions", "pageMargins", "pageSetup")
)
# Los atributos con prefijo de una revisión: en otra hoja, su prefijo puede no estar declarado.
_RX_PREFIXED = re.compile(rb"""\s(?!xml:|r:)[\w.-]+:[\w.-]+\s*=\s*("[^"]*"|'[^']*')""")


def holder_of(root: Node, kind: str) -> Node:
    """La lista de ese tipo que tiene la hoja; si no la tiene, una nueva."""
    found = root.find(kind)
    if found is None:
        found = new_node(f"{MAIN}{kind}", f"{root.prefix}{kind}")
        insert_in_order(root, found)
    return found


def insert_in_order(root: Node, node: Node) -> None:
    """Pone un elemento en el sitio que le toca entre los de la hoja."""
    place = _ORDER.index(node.local)
    after = next(
        (c for c in root.children if c.local not in _ORDER or _ORDER.index(c.local) > place), None
    )
    if after is None:
        root.append(node)
    else:
        root.replace(after, [node, after])


def portable(node: Node) -> Node:
    """El mismo elemento, sin lo que en otra hoja no se entendería."""
    for item in node.walk():
        item.tag = _RX_PREFIXED.sub(b"", item.tag)
    return node
