"""Pasa por un cambio todas las fórmulas de un libro: celdas, reglas, nombres, dibujos y gráficos."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from html import unescape

from domain.formulas.moving import BROKEN
from domain.sheets.workbook import SheetInfo, WorkbookInfo
from services.ooxml.package import Package
from services.ooxml.structure.drawings import change_box_formulas, change_links
from services.ooxml.structure.parts import put_tree, related, table_parts, tree_of
from services.ooxml.structure.sheet_cells import Change, change_formulas
from services.ooxml.structure.sheet_parts import change_node, change_sheet_formulas
from services.ooxml.structure.tables import change_table_formulas
from services.ooxml.xml_tree import Node

# Recibe la fórmula y la hoja donde está; None si no es de ninguna.
ChangeAt = Callable[[str, str | None], str]

_CONTROL_FORMULAS = ("fmlaLink", "fmlaRange", "fmlaTxbx", "fmlaGroup")


def change_other_sheets(
    package: Package,
    info: WorkbookInfo,
    change: ChangeAt,
    sheet_name: str,
    tables: Sequence[str],
    skip: SheetInfo | None = None,
) -> None:
    """
    Las celdas, reglas, validaciones y tablas de todas las hojas menos skip.

    sheet_name y tables son los nombres que el cambio toca: una hoja que no los trae no se abre, y
    queda igual byte a byte.
    """
    for sheet in info.sheets:
        if sheet is skip or not sheet.has_cells:
            continue
        change_sheet(package, sheet.part, _at(change, sheet.name), sheet_name, tables)


def change_sheet(
    package: Package, part: str, change: Change, sheet_name: str, tables: Sequence[str]
) -> None:
    """Las fórmulas de una hoja y de sus tablas. sheet_name y tables, como en change_other_sheets."""
    if mentions(package.parts[part].data, sheet_name, tables):
        tree = tree_of(package, part)
        data = tree.root.find("sheetData")
        if data is not None:
            change_formulas(data, change)
        change_sheet_formulas(tree.root, change)
        put_tree(package, part, tree)
    for table in table_parts(package, part):
        change_table_formulas(table, change)
        put_tree(package, table.part, table.tree)


def change_drawings(package: Package, info: WorkbookInfo, change: ChangeAt) -> None:
    """Lo que las formas, los controles y los gráficos de todas las hojas toman de las celdas."""
    for sheet in info.sheets:
        change_sheet_drawings(package, sheet.part, _at(change, sheet.name))


def change_sheet_drawings(package: Package, sheet_part: str, change: Change) -> None:
    for part in related(package, sheet_part, "vmlDrawing"):
        tree = tree_of(package, part)
        change_box_formulas(tree.root, change)
        put_tree(package, part, tree)
    for part in related(package, sheet_part, "ctrlProp"):
        tree = tree_of(package, part)
        for name in _CONTROL_FORMULAS:
            if text := tree.root.get(name):
                tree.root.set(name, change(text))
        put_tree(package, part, tree)
    for part in related(package, sheet_part, "drawing"):
        tree = tree_of(package, part)
        change_links(tree.root, change)
        put_tree(package, part, tree)
        for chart in related(package, part, "chart") + related(package, part, "chartEx"):
            plot = tree_of(package, chart)
            _change_chart(plot.root, change)
            put_tree(package, chart, plot)


def _change_chart(parent: Node, change: Change) -> None:
    """Excel quita de la serie el título o las categorías que se quedan sin celdas."""
    for node in parent.children:
        if node.local == "f":
            change_node(node, change)
            continue
        _change_chart(node, change)
        broken = any(n.local == "f" and BROKEN in n.text for n in node.walk())
        if broken and parent.local == "ser" and node.local in ("tx", "cat"):
            parent.remove(node)


def _at(change: ChangeAt, home: str) -> Change:
    return lambda text: change(text, home)


def mentions(data: bytes, sheet: str, tables: Sequence[str]) -> bool:
    """Si la parte puede nombrar esa hoja o alguna de esas tablas."""
    # Una letra puede venir como &#243;, y un apóstrofo va doble en el nombre de una hoja.
    text = unescape(data.decode("utf-8", "ignore")).casefold()
    # Una hoja va seguida de ! o, si es la primera de varias, de dos puntos.
    named = re.escape(sheet.replace("'", "''").casefold()) + "'?[!:]"
    return re.search(named, text) is not None or any(table.casefold() in text for table in tables)
